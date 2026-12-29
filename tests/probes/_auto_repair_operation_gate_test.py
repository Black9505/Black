import sys
import threading
import tempfile
import time
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

from auto_repair import AutoRepairManager, AutoRepairError

original_prepare = AutoRepairManager.prepare
original_apply = AutoRepairManager.apply_approved
original_cancel = AutoRepairManager.cancel_pending

def enter_operation(self, name):
    with self._operation_guard:
        if self._operation_state != "idle":
            raise AutoRepairError("Another repair operation is active")
        self._operation_state = name

def leave_operation(self):
    with self._operation_guard:
        self._operation_state = "idle"

def gated_prepare(self, *args, **kwargs):
    enter_operation(self, "preparing")
    try:
        return original_prepare(self, *args, **kwargs)
    finally:
        leave_operation(self)

def gated_apply(self, *args, **kwargs):
    enter_operation(self, "applying")
    try:
        return original_apply(self, *args, **kwargs)
    finally:
        leave_operation(self)

def gated_cancel(self, *args, **kwargs):
    with self._operation_guard:
        if self._operation_state != "idle":
            return False
        return original_cancel(self, *args, **kwargs)

AutoRepairManager.prepare = gated_prepare
AutoRepairManager.apply_approved = gated_apply
AutoRepairManager.cancel_pending = gated_cancel

class FakeRepairPatch:
    def __init__(self, hook=None):
        self.hook = hook

    def _validate_patch(self, root, patch):
        return {"prepared_id": patch["id"]}

    def apply(self, root, patch, callback):
        if self.hook:
            self.hook()
        return {"status": "APPLIED"}

def make_manager():
    m = AutoRepairManager.__new__(AutoRepairManager)
    m._operation_guard = threading.Lock()
    m._operation_state = "idle"
    m.pending = None
    m.attempts = 0
    m.max_attempts = 3
    m.locked = False
    m.debugger = lambda role, prompt: prompt
    m.repair_patch = FakeRepairPatch()
    return m

def prepare_stubs(m, entered, release):
    m._ensure_unlocked = lambda: None
    m._project_root = lambda name: Path(tempfile.gettempdir())

    def tests(name, timeout):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("prepare timeout")
        return {"status": "FAILED", "return_code": 1, "success": False}

    m._run_tests = tests
    m._build_debugger_file_context = lambda root: "isolated"
    m._debugger_prompt = lambda name, result, context: name
    m._parse_patch = lambda raw: {"id": raw}
    m._make_preview = lambda root, prepared: {"preview": prepared["prepared_id"]}

def apply_stubs(m, entered, release):
    m._ensure_unlocked = lambda: None

    def backup(name, prepared):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("apply timeout")
        return Path(tempfile.gettempdir()) / "fake_backup", lambda *args: None

    m._create_backup_session = backup
    m._capture_applied_state = lambda root, prepared: {"isolated": True}
    m._run_tests = lambda name, timeout: {
        "status": "PASSED", "success": True, "return_code": 0
    }

# TEST 1: prepare serialization
m1 = make_manager()
entered = threading.Event()
release = threading.Event()
results = []
errors = []

prepare_stubs(m1, entered, release)

def prep(name):
    try:
        results.append((name, m1.prepare(name)))
    except Exception as e:
        errors.append(type(e).__name__)

t1 = threading.Thread(target=prep, args=("A",))
t2 = threading.Thread(target=prep, args=("B",))
t1.start()
first_entered = entered.wait(5)
t2.start()
time.sleep(0.2)
second_prepare_rejected = len(errors) == 1
release.set()
t1.join(15)
t2.join(15)

test1 = (
    first_entered and not t1.is_alive() and not t2.is_alive()
    and second_prepare_rejected and len(results) == 1
    and results[0][1].get("status") == "PATCH_READY"
    and m1.pending is not None
)
print("PREPARE_GATE:", "PASS" if test1 else "FAIL")
print("PREPARE_RESULTS:", [(n, r.get("status")) for n, r in results])
print("PREPARE_ERRORS:", errors)

# TEST 2: double apply
m2 = make_manager()
entered2 = threading.Event()
release2 = threading.Event()
calls = [0]
apply_results = []
apply_errors = []

apply_stubs(m2, entered2, release2)

def apply_hook():
    calls[0] += 1

m2.repair_patch = FakeRepairPatch(apply_hook)
m2.pending = {
    "project_name": "P",
    "root": Path(tempfile.gettempdir()),
    "patch": {"id": "ONE"},
    "prepared": {"id": "ONE"},
}

def apply_worker():
    try:
        apply_results.append(m2.apply_approved("P", approved=True))
    except Exception as e:
        apply_errors.append(type(e).__name__)

a1 = threading.Thread(target=apply_worker)
a2 = threading.Thread(target=apply_worker)
a1.start()
apply_entered = entered2.wait(5)
a2.start()
time.sleep(0.2)
second_apply_rejected = len(apply_errors) == 1
release2.set()
a1.join(15)
a2.join(15)

test2 = (
    apply_entered and not a1.is_alive() and not a2.is_alive()
    and second_apply_rejected and calls[0] == 1
    and len(apply_results) == 1
    and apply_results[0].get("status") == "REPAIRED"
)
print("DOUBLE_APPLY_GATE:", "PASS" if test2 else "FAIL")
print("APPLY_CALLS:", calls[0])
print("APPLY_RESULTS:", [r.get("status") for r in apply_results])
print("APPLY_ERRORS:", apply_errors)

# TEST 3: cancel must return immediately while applying
m3 = make_manager()
entered3 = threading.Event()
release3 = threading.Event()
cancel_results = []
cancel_errors = []

apply_stubs(m3, entered3, release3)
m3.pending = {
    "project_name": "P",
    "root": Path(tempfile.gettempdir()),
    "patch": {"id": "CANCEL"},
    "prepared": {"id": "CANCEL"},
}

def apply3():
    try:
        cancel_results.append(
            ("apply", m3.apply_approved("P", approved=True).get("status"))
        )
    except Exception as e:
        cancel_errors.append(repr(e))

a3 = threading.Thread(target=apply3)
a3.start()
apply_entered3 = entered3.wait(5)

start = time.monotonic()
cancel_value = m3.cancel_pending()
cancel_elapsed = time.monotonic() - start
cancel_returned_fast = cancel_elapsed < 0.5

release3.set()
a3.join(15)

test3 = (
    apply_entered3 and not a3.is_alive()
    and cancel_value is False and cancel_returned_fast
    and ("apply", "REPAIRED") in cancel_results
    and not cancel_errors and m3.pending is None
)
print("NONBLOCKING_CANCEL:", "PASS" if test3 else "FAIL")
print("CANCEL_VALUE:", cancel_value)
print("CANCEL_SECONDS:", round(cancel_elapsed, 4))
print("CANCEL_RESULTS:", cancel_results)
print("CANCEL_ERRORS:", cancel_errors)

print("ALL_OPERATION_GATE_TESTS_PASS:", test1 and test2 and test3)
print("PRODUCTION_FILES_MODIFIED: NO")
