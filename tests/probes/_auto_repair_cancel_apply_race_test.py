import sys
import threading
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

from auto_repair import AutoRepairManager

apply_entered = threading.Event()
release_apply = threading.Event()
apply_calls = 0
results = []
errors = []

class FakeRepairPatch:
    def apply(self, root, patch, backup_callback):
        global apply_calls
        apply_calls += 1
        return {"status": "APPLIED", "patch_id": patch["id"]}

class TestManager(AutoRepairManager):
    def _ensure_unlocked(self):
        pass

    def _create_backup_session(self, project_name, prepared):
        apply_entered.set()
        if not release_apply.wait(timeout=15):
            raise TimeoutError("Test release timed out")
        return Path(tempfile.gettempdir()) / "isolated_fake_backup", lambda *args: None

    def _capture_applied_state(self, root, prepared):
        return {"isolated": True}

    def _run_tests(self, project_name, timeout):
        return {"status": "PASSED", "success": True, "return_code": 0}

manager = TestManager.__new__(TestManager)
manager.pending = {
    "project_name": "PROJECT_TEST",
    "root": Path(tempfile.gettempdir()),
    "patch": {"id": "CANCEL_RACE_PATCH"},
    "prepared": {"id": "CANCEL_RACE_PATCH"},
}
manager.attempts = 0
manager.max_attempts = 3
manager.locked = False
manager.repair_patch = FakeRepairPatch()

def apply_worker():
    try:
        results.append(manager.apply_approved("PROJECT_TEST", approved=True))
    except Exception as exc:
        errors.append(repr(exc))

thread = threading.Thread(target=apply_worker)
thread.start()

entered = apply_entered.wait(timeout=10)
print("APPLY_REACHED_BACKUP_STAGE:", entered)

cancel_result = None
if entered:
    try:
        cancel_result = manager.cancel_pending()
    except Exception as exc:
        errors.append("CANCEL: " + repr(exc))

print("CANCEL_RESULT:", repr(cancel_result))
print("PENDING_AFTER_CANCEL:", manager.pending is None)

release_apply.set()
thread.join(timeout=20)

print("THREAD_FINISHED:", not thread.is_alive())
print("ERRORS:", errors)
print("APPLY_CALLS:", apply_calls)
print("APPLY_RESULTS:", [r.get("status") for r in results])
print("FINAL_ATTEMPTS:", manager.attempts)
print("CANCEL_DURING_APPLY_RACE_REPRODUCED:", (
    entered
    and not thread.is_alive()
    and not errors
    and manager.pending is None
    and apply_calls == 1
    and len(results) == 1
    and results[0].get("status") == "REPAIRED"
))
