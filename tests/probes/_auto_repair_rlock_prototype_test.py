import sys
import threading
import tempfile
import time
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

from auto_repair import AutoRepairManager, AutoRepairError

# Prototype-only synchronization. Production source is not modified.
_original_prepare = AutoRepairManager.prepare
_original_apply = AutoRepairManager.apply_approved
_original_cancel = AutoRepairManager.cancel_pending

def locked_prepare(self, *args, **kwargs):
    with self._operation_lock:
        return _original_prepare(self, *args, **kwargs)

def locked_apply(self, *args, **kwargs):
    with self._operation_lock:
        return _original_apply(self, *args, **kwargs)

def locked_cancel(self, *args, **kwargs):
    with self._operation_lock:
        return _original_cancel(self, *args, **kwargs)

AutoRepairManager.prepare = locked_prepare
AutoRepairManager.apply_approved = locked_apply
AutoRepairManager.cancel_pending = locked_cancel

class FakeRepairPatch:
    def __init__(self, apply_hook=None):
        self.apply_hook = apply_hook

    def _validate_patch(self, root, patch):
        return {"prepared_id": patch["id"]}

    def apply(self, root, patch, backup_callback):
        if self.apply_hook:
            self.apply_hook()
        return {"status": "APPLIED", "patch_id": patch["id"]}

def make_manager():
    manager = AutoRepairManager.__new__(AutoRepairManager)
    manager._operation_lock = threading.RLock()
    manager.pending = None
    manager.attempts = 0
    manager.max_attempts = 3
    manager.locked = False
    manager.debugger = lambda role, prompt: prompt
    manager.repair_patch = FakeRepairPatch()
    return manager

def prepare_stubs(manager, entered, release):
    manager._ensure_unlocked = lambda: None
    manager._project_root = lambda name: Path(tempfile.gettempdir())

    def run_tests(name, timeout):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("prepare release timeout")
        return {"status": "FAILED", "return_code": 1, "success": False}

    manager._run_tests = run_tests
    manager._build_debugger_file_context = lambda root: "isolated"
    manager._debugger_prompt = lambda name, result, context: name
    manager._parse_patch = lambda raw: {"id": raw}
    manager._make_preview = lambda root, prepared: {"preview": prepared["prepared_id"]}

def apply_stubs(manager, entered, release):
    manager._ensure_unlocked = lambda: None

    def backup(name, prepared):
        entered.set()
        if not release.wait(10):
            raise TimeoutError("apply release timeout")
        return Path(tempfile.gettempdir()) / "fake_backup", lambda *args: None

    manager._create_backup_session = backup
    manager._capture_applied_state = lambda root, prepared: {"isolated": True}
    manager._run_tests = lambda name, timeout: {
        "status": "PASSED", "success": True, "return_code": 0
    }

def join_all(threads):
    for thread in threads:
        thread.join(timeout=15)
    return all(not thread.is_alive() for thread in threads)

# TEST 1: concurrent prepare must not overwrite pending.
m1 = make_manager()
p_entered = threading.Event()
p_release = threading.Event()
prepare_results = []
prepare_errors = []

prepare_stubs(m1, p_entered, p_release)

def prepare_worker(name):
    try:
        prepare_results.append((name, m1.prepare(name)))
    except Exception as exc:
        prepare_errors.append((name, type(exc).__name__, str(exc)))

t1 = threading.Thread(target=prepare_worker, args=("PROJECT_A",))
t2 = threading.Thread(target=prepare_worker, args=("PROJECT_B",))
t1.start()
prepare_entered = p_entered.wait(5)
t2.start()
time.sleep(0.2)
p_release.set()
prepare_finished = join_all([t1, t2])

prepare_pass = (
    prepare_entered and prepare_finished
    and len(prepare_results) == 1
    and prepare_results[0][1].get("status") == "PATCH_READY"
    and len(prepare_errors) == 1
    and prepare_errors[0][1] == "AutoRepairError"
    and m1.pending is not None
    and m1.pending["project_name"] == prepare_results[0][0]
)
print("PREPARE_SERIALIZATION:", "PASS" if prepare_pass else "FAIL")
print("PREPARE_RESULTS:", [(n, r.get("status")) for n, r in prepare_results])
print("PREPARE_ERRORS:", prepare_errors)
print("PREPARE_PENDING:", m1.pending.get("project_name") if m1.pending else None)

# TEST 2: concurrent apply must apply the same patch only once.
m2 = make_manager()
a_entered = threading.Event()
a_release = threading.Event()
apply_calls = 0
apply_results = []
apply_errors = []
apply_count_lock = threading.Lock()

def counted_apply():
    global apply_calls
    with apply_count_lock:
        apply_calls += 1
    a_entered.set()
    if not a_release.wait(10):
        raise TimeoutError("apply release timeout")

m2.repair_patch = FakeRepairPatch(counted_apply)
apply_stubs(m2, a_entered, a_release)
m2.pending = {
    "project_name": "PROJECT_TEST",
    "root": Path(tempfile.gettempdir()),
    "patch": {"id": "ONE_PATCH"},
    "prepared": {"id": "ONE_PATCH"},
}

def apply_worker():
    try:
        apply_results.append(m2.apply_approved("PROJECT_TEST", approved=True))
    except Exception as exc:
        apply_errors.append(type(exc).__name__)

a1 = threading.Thread(target=apply_worker)
a2 = threading.Thread(target=apply_worker)
a1.start()
apply_entered = a_entered.wait(5)
a2.start()
time.sleep(0.2)
a_release.set()
apply_finished = join_all([a1, a2])

apply_pass = (
    apply_entered and apply_finished
    and apply_calls == 1
    and len(apply_results) == 1
    and apply_results[0].get("status") == "REPAIRED"
    and len(apply_errors) == 1
    and apply_errors[0] == "AutoRepairError"
    and m2.pending is None
)
print("DOUBLE_APPLY_BLOCKED:", "PASS" if apply_pass else "FAIL")
print("APPLY_CALLS:", apply_calls)
print("APPLY_RESULTS:", [r.get("status") for r in apply_results])
print("APPLY_ERRORS:", apply_errors)

# TEST 3: cancel waits for apply; it cannot report a false cancellation.
m3 = make_manager()
c_entered = threading.Event()
c_release = threading.Event()
cancel_results = []
cancel_errors = []
cancel_started = threading.Event()

apply_stubs(m3, c_entered, c_release)
m3.repair_patch = FakeRepairPatch()
m3.pending = {
    "project_name": "PROJECT_CANCEL",
    "root": Path(tempfile.gettempdir()),
    "patch": {"id": "CANCEL_PATCH"},
    "prepared": {"id": "CANCEL_PATCH"},
}

def cancel_apply_worker():
    try:
        apply_results_local = m3.apply_approved(
            "PROJECT_CANCEL", approved=True
        )
        cancel_results.append(("apply", apply_results_local.get("status")))
    except Exception as exc:
        cancel_errors.append(("apply", type(exc).__name__))

def cancel_worker():
    cancel_started.set()
    try:
        cancel_results.append(("cancel", m3.cancel_pending()))
    except Exception as exc:
        cancel_errors.append(("cancel", repr(exc)))

ta = threading.Thread(target=cancel_apply_worker)
ta.start()
cancel_entered = c_entered.wait(5)
tc = threading.Thread(target=cancel_worker)
tc.start()
cancel_started.wait(5)
time.sleep(0.2)
cancel_was_blocked = tc.is_alive()
c_release.set()
cancel_finished = join_all([ta, tc])

cancel_pass = (
    cancel_entered and cancel_finished and cancel_was_blocked
    and not cancel_errors
    and ("apply", "REPAIRED") in cancel_results
    and ("cancel", False) in cancel_results
    and m3.pending is None
)
print("CANCEL_APPLY_SERIALIZATION:", "PASS" if cancel_pass else "FAIL")
print("CANCEL_WAS_BLOCKED:", cancel_was_blocked)
print("CANCEL_RESULTS:", cancel_results)
print("CANCEL_ERRORS:", cancel_errors)

print("ALL_RLOCK_PROTOTYPE_TESTS_PASS:", (
    prepare_pass and apply_pass and cancel_pass
))
print("PRODUCTION_FILES_MODIFIED: NO")
