import sys
import json
import tempfile
import threading
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
spec = importlib.util.spec_from_file_location("auto_repair_candidate", CANDIDATE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
AutoRepairManager = module.AutoRepairManager


class FakeRunner:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0

    def run_tests(self, project_name, timeout=60):
        self.calls += 1
        if self.calls == 1:
            self.entered.set()
            if not self.release.wait(10):
                raise RuntimeError("test release timeout")
        return {
            "success": False,
            "status": "FAILED",
            "return_code": 1,
            "output": "controlled failure",
        }


class FakePatch:
    def _get_project_root(self, root):
        return root

    def _validate_patch(self, root, patch):
        return [{
            "relative": "sample.txt",
            "action": "replace",
            "original": b"old",
            "content": "new",
        }]


def make_manager(workspace, backups, runner):
    manager = AutoRepairManager(
        workspace_root=workspace,
        debugger=lambda role, prompt: json.dumps({
            "version": 1,
            "project": "PROJECT_A",
            "changes": [],
        }),
        backup_root=backups,
        test_runner=runner,
        repair_patch=FakePatch(),
    )
    manager._build_debugger_file_context = lambda root: ""
    manager._debugger_prompt = lambda *args: ""
    manager._make_preview = lambda *args: "TEST PREVIEW"
    return manager


def main():
    with tempfile.TemporaryDirectory(prefix="black_candidate_") as temp:
        base = Path(temp)
        workspace = base / "workspace"
        backups = base / "backups"
        workspace.mkdir()
        backups.mkdir()

        for name in ("PROJECT_A", "PROJECT_B"):
            project = workspace / name
            project.mkdir()
            (project / "sample.txt").write_text("old", encoding="utf-8")

        runner = FakeRunner()
        manager_a = make_manager(workspace, backups, runner)
        manager_b = make_manager(workspace, backups, runner)

        results = []
        errors = []

        def prepare_a():
            try:
                results.append(manager_a.prepare("PROJECT_A")["status"])
            except Exception as exc:
                errors.append(("A", type(exc).__name__, str(exc)))

        thread = threading.Thread(target=prepare_a)
        thread.start()

        assert runner.entered.wait(5), "Manager A did not enter test runner"

        try:
            manager_b.prepare("PROJECT_B")
            second_prepare_blocked = False
        except module.AutoRepairError:
            second_prepare_blocked = True

        runner.release.set()
        thread.join(10)

        print("FIRST_PREPARE_FINISHED:", not thread.is_alive())
        print("FIRST_PREPARE_RESULTS:", results)
        print("SECOND_PREPARE_BLOCKED:", second_prepare_blocked)
        print("OWNER_HAS_PENDING:", manager_a.pending is not None)
        print("OTHER_HAS_NO_PENDING:", manager_b.pending is None)

        try:
            manager_b.apply_approved("PROJECT_A", approved=True)
            foreign_apply_blocked = False
        except module.AutoRepairError:
            foreign_apply_blocked = True

        print("FOREIGN_APPLY_BLOCKED:", foreign_apply_blocked)

        cancel_result = manager_a.cancel_pending()
        print("OWNER_CANCEL_RESULT:", cancel_result)

        try:
            result = manager_b.prepare("PROJECT_B")
            second_prepare_after_cancel = result["status"]
        except Exception as exc:
            second_prepare_after_cancel = type(exc).__name__ + ": " + str(exc)

        print("SECOND_PREPARE_AFTER_CANCEL:", second_prepare_after_cancel)
        print("THREAD_ERRORS:", errors)

        passed = (
            not thread.is_alive()
            and results == ["PATCH_READY"]
            and second_prepare_blocked
            and manager_a.pending is None
            and manager_b.pending is not None
            and foreign_apply_blocked
            and cancel_result is True
            and second_prepare_after_cancel == "PATCH_READY"
            and not errors
        )
        print("CANDIDATE_INTEGRATION_TEST:", "PASS" if passed else "FAIL")


if __name__ == "__main__":
    main()

