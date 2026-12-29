import sys
import json
import tempfile
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
spec = importlib.util.spec_from_file_location(
    "auto_repair_candidate_critical_lock", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

AutoRepairManager = module.AutoRepairManager


class FakeRunner:
    def __init__(self):
        self.calls = 0

    def run_tests(self, project_name, timeout=60):
        self.calls += 1
        return {
            "success": False,
            "status": "FAILED",
            "return_code": 1,
            "output": "controlled failure",
        }


class FakePatch:
    def __init__(self):
        self.apply_calls = 0

    def _get_project_root(self, root):
        return root

    def _validate_patch(self, root, patch):
        return [{
            "relative": "sample.txt",
            "action": "replace",
            "original": b"old",
            "content": "new",
        }]

    def apply(self, root, patch, backup_callback):
        self.apply_calls += 1
        return {"ok": True}


def make_manager(workspace, backups, runner, patch):
    manager = AutoRepairManager(
        workspace_root=workspace,
        debugger=lambda role, prompt: json.dumps({
            "version": 1,
            "project": "PROJECT_A",
            "changes": [],
        }),
        backup_root=backups,
        test_runner=runner,
        repair_patch=patch,
    )
    manager._build_debugger_file_context = lambda root: ""
    manager._debugger_prompt = lambda *args: ""
    manager._make_preview = lambda *args: "TEST PREVIEW"
    manager._create_backup_session = lambda project_name, prepared: (
        backups / "fake-session",
        lambda *args: None,
    )
    return manager


def main():
    with tempfile.TemporaryDirectory(
        prefix="black_critical_lock_"
    ) as temp:
        base = Path(temp)
        workspace = base / "workspace"
        backups = base / "backups"
        project = workspace / "PROJECT_A"

        workspace.mkdir()
        backups.mkdir()
        project.mkdir()
        (project / "sample.txt").write_text("old", encoding="utf-8")

        runner = FakeRunner()
        patch = FakePatch()

        manager = make_manager(workspace, backups, runner, patch)

        prepared = manager.prepare("PROJECT_A")
        assert prepared["status"] == "PATCH_READY", prepared

        def fail_state_check(root, prepared):
            raise RuntimeError("CONTROLLED_STATE_CHECK_FAILURE")

        manager._capture_applied_state = fail_state_check

        result = manager.apply_approved(
            "PROJECT_A",
            approved=True,
        )

        lock_file = Path(manager.lock_file)
        lock_exists = lock_file.is_file()

        lock_data = {}
        if lock_exists:
            lock_data = json.loads(
                lock_file.read_text(encoding="utf-8")
            )

        persistent_reason_ok = (
            "CONTROLLED_STATE_CHECK_FAILURE"
            in lock_data.get("reason", "")
        )

        restarted = make_manager(
            workspace,
            backups,
            FakeRunner(),
            FakePatch(),
        )

        restart_detected_lock = (
            restarted.locked is True
            and restarted.lock_persisted is True
        )

        try:
            restarted.prepare("PROJECT_A")
            prepare_blocked = False
        except module.AutoRepairError:
            prepare_blocked = True

        print("PREPARE_STATUS:", prepared["status"])
        print("CRITICAL_RESULT:", result["status"])
        print("MANAGER_LOCKED:", manager.locked)
        print("LOCK_PERSISTED:", manager.lock_persisted)
        print("LOCK_FILE_EXISTS:", lock_exists)
        print("LOCK_REASON_VALID:", persistent_reason_ok)
        print("FAKE_APPLY_CALLS:", patch.apply_calls)
        print("RESTART_DETECTED_LOCK:", restart_detected_lock)
        print("RESTART_PREPARE_BLOCKED:", prepare_blocked)

        checks = [
            result["status"] == "CRITICAL_STATE_CHECK_FAILURE",
            manager.locked is True,
            manager.lock_persisted is True,
            lock_exists,
            persistent_reason_ok,
            patch.apply_calls == 1,
            restart_detected_lock,
            prepare_blocked,
        ]

        print("CRITICAL_LOCK_CHECKS:", sum(checks), "/", len(checks))
        print(
            "CANDIDATE_CRITICAL_LOCK_TEST:",
            "PASS" if all(checks) else "FAIL",
        )


if __name__ == "__main__":
    main()
