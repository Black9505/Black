import sys
import threading
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

from auto_repair import AutoRepairManager

barrier = threading.Barrier(2, timeout=15)
results = []
errors = []
results_lock = threading.Lock()

class FakeRepairPatch:
    def _validate_patch(self, root, patch):
        return {"prepared_id": patch["id"]}

class TestManager(AutoRepairManager):
    def _ensure_unlocked(self):
        pass

    def _project_root(self, project_name):
        return Path(tempfile.gettempdir())

    def _run_tests(self, project_name, timeout):
        barrier.wait()
        return {
            "status": "FAILED",
            "return_code": 1,
            "success": False,
        }

    def _build_debugger_file_context(self, root):
        return "isolated-test-context"

    def _debugger_prompt(self, project_name, test_result, file_context):
        return project_name

    def _parse_patch(self, raw_response):
        return {"id": raw_response}

    def _make_preview(self, root, prepared):
        return {"preview_id": prepared["prepared_id"]}

manager = TestManager.__new__(TestManager)
manager.pending = None
manager.attempts = 0
manager.max_attempts = 3
manager.locked = False
manager.debugger = lambda role, prompt: str(threading.get_ident())
manager.repair_patch = FakeRepairPatch()

def worker(name):
    try:
        result = manager.prepare(name)
        with results_lock:
            results.append((name, result))
    except Exception as exc:
        with results_lock:
            errors.append((name, repr(exc)))

threads = [
    threading.Thread(target=worker, args=("PROJECT_A",)),
    threading.Thread(target=worker, args=("PROJECT_B",)),
]

for thread in threads:
    thread.start()

for thread in threads:
    thread.join(timeout=20)

print("THREADS_FINISHED:", all(not t.is_alive() for t in threads))
print("ERRORS:", errors)
print("RESULT_STATUSES:", [
    (name, result.get("status")) for name, result in results
])
print("RESULT_COUNT:", len(results))
print("FINAL_PENDING_PROJECT:", (
    manager.pending.get("project_name") if manager.pending else None
))
print("FINAL_PENDING_PATCH_ID:", (
    manager.pending.get("patch", {}).get("id") if manager.pending else None
))

race = (
    all(not t.is_alive() for t in threads)
    and not errors
    and len(results) == 2
    and all(result.get("status") == "PATCH_READY" for _, result in results)
    and manager.pending is not None
)

print("CONCURRENT_PREPARE_OVERWRITE_REPRODUCED:", race)
