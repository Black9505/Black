import sys
import json
import tempfile
import threading
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
spec = importlib.util.spec_from_file_location("auto_repair_candidate_apply", CANDIDATE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
AutoRepairManager = module.AutoRepairManager


class FakeRunner:
    def __init__(self):
        self.calls = 0

    def run_tests(self, project_name, timeout=60):
        self.calls += 1
        passed = self.calls >= 2
        return {
            "success": passed,
            "status": "PASSED" if passed else "FAILED",
            "return_code": 0 if passed else 1,
            "output": "controlled test result",
        }


class FakePatch:
    def __init__(self):
        self.apply_calls = 0
        self.apply_entered = threading.Event()
        self.apply_release = threading.Event()
        self.block_apply = False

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
        self.apply_entered.set()

        if self.block_apply:
            if not self.apply_release.wait(10):
                raise RuntimeError("controlled apply timeout")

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
    manager._capture_applied_state = lambda root, prepared: {
        "sample.txt": {
            "identity": (1, 1),
            "sha256": "controlled",
        }
    }
    return manager


def create_workspace(base):
    workspace = base / "workspace"
    backups = base / "backups"
    workspace.mkdir()
    backups.mkdir()
    project = workspace / "PROJECT_A"
    project.mkdir()
    (project / "sample.txt").write_text("old", encoding="utf-8")
    return workspace, backups


def test_backup_failure_and_retry(base):
    workspace, backups = create_workspace(base)
    runner = FakeRunner()
    patch = FakePatch()
    manager = make_manager(workspace, backups, runner, patch)

    backup_calls = {"count": 0}

    def controlled_backup(project_name, prepared):
        backup_calls["count"] += 1
        if backup_calls["count"] == 1:
            raise RuntimeError("BACKUP_WRITE: simulated failure")
        return backups / "fake-session", lambda *args: None

    manager._create_backup_session = controlled_backup

    prepared = manager.prepare("PROJECT_A")
    assert prepared["status"] == "PATCH_READY", prepared

    failed = manager.apply_approved("PROJECT_A", approved=True)
    pending_after_failure = manager.pending is not None

    foreign = make_manager(workspace, backups, runner, FakePatch())
    try:
        foreign.prepare("PROJECT_A")
        foreign_blocked = False
    except module.AutoRepairError:
        foreign_blocked = True

    retried = manager.apply_approved("PROJECT_A", approved=True)

    print("BACKUP_FAILURE_STATUS:", failed["status"])
    print("PENDING_RETAINED_AFTER_BACKUP_FAILURE:", pending_after_failure)
    print("FOREIGN_MANAGER_BLOCKED_DURING_PENDING:", foreign_blocked)
    print("RETRY_STATUS:", retried["status"])
    print("RETRY_APPLY_CALLS:", patch.apply_calls)
    print("PENDING_CLEARED_AFTER_SUCCESS:", manager.pending is None)

    return (
        failed["status"] == "BACKUP_FAILED"
        and pending_after_failure
        and foreign_blocked
        and retried["status"] == "REPAIRED"
        and patch.apply_calls == 1
        and manager.pending is None
    )


def test_apply_exclusion_and_cancel(base):
    workspace, backups = create_workspace(base)
    runner = FakeRunner()
    patch = FakePatch()
    patch.block_apply = True

    manager = make_manager(workspace, backups, runner, patch)
    manager._create_backup_session = lambda project_name, prepared: (
        backups / "fake-session",
        lambda *args: None,
    )

    prepared = manager.prepare("PROJECT_A")
    assert prepared["status"] == "PATCH_READY", prepared

    results = []
    errors = []

    def apply_worker():
        try:
            results.append(
                manager.apply_approved("PROJECT_A", approved=True)["status"]
            )
        except Exception as exc:
            errors.append((type(exc).__name__, str(exc)))

    thread = threading.Thread(target=apply_worker)
    thread.start()

    assert patch.apply_entered.wait(5), "Apply did not enter fake patch"

    try:
        manager.apply_approved("PROJECT_A", approved=True)
        second_apply_blocked = False
    except module.AutoRepairError:
        second_apply_blocked = True

    cancel_result = manager.cancel_pending()
    patch.apply_release.set()
    thread.join(10)

    print("SECOND_APPLY_BLOCKED:", second_apply_blocked)
    print("CANCEL_DURING_APPLY_RESULT:", cancel_result)
    print("APPLY_THREAD_FINISHED:", not thread.is_alive())
    print("APPLY_RESULTS:", results)
    print("APPLY_CALLS:", patch.apply_calls)
    print("APPLY_ERRORS:", errors)

    return (
        second_apply_blocked
        and cancel_result is False
        and not thread.is_alive()
        and results == ["REPAIRED"]
        and patch.apply_calls == 1
        and not errors
    )


def main():
    with tempfile.TemporaryDirectory(prefix="black_apply_candidate_") as temp:
        base = Path(temp)
        first = test_backup_failure_and_retry(base / "case1") if False else None

        case1 = base / "case1"
        case2 = base / "case2"
        case1.mkdir()
        case2.mkdir()

        backup_retry_ok = test_backup_failure_and_retry(case1)
        concurrency_ok = test_apply_exclusion_and_cancel(case2)

        print("BACKUP_RETRY_TEST:", "PASS" if backup_retry_ok else "FAIL")
        print("APPLY_CONCURRENCY_TEST:", "PASS" if concurrency_ok else "FAIL")
        print(
            "CANDIDATE_APPLY_TEST:",
            "PASS" if backup_retry_ok and concurrency_ok else "FAIL",
        )


if __name__ == "__main__":
    main()
