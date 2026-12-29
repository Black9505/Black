import sys
import json
import tempfile
import threading
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
spec = importlib.util.spec_from_file_location(
    "auto_repair_candidate_workspace", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
AutoRepairManager = module.AutoRepairManager


class GateRunner:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def run_tests(self, project_name, timeout=60):
        self.entered.set()
        if not self.release.wait(10):
            raise RuntimeError("workspace gate timeout")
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


def make_manager(workspace, backups, project, runner=None):
    manager = AutoRepairManager(
        workspace_root=workspace,
        debugger=lambda role, prompt: json.dumps({
            "version": 1,
            "project": project,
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


def test_independent_workspaces(base):
    managers = []
    runners = []

    for name in ("A", "B"):
        workspace = base / ("workspace_" + name)
        backups = base / ("backups_" + name)
        project = workspace / ("PROJECT_" + name)

        workspace.mkdir()
        backups.mkdir()
        project.mkdir()
        (project / "sample.txt").write_text("old", encoding="utf-8")

        runner = GateRunner()
        manager = make_manager(
            workspace, backups, "PROJECT_" + name, runner
        )
        managers.append(manager)
        runners.append(runner)

    results = []
    errors = []

    def worker(manager, project):
        try:
            results.append(manager.prepare(project)["status"])
        except Exception as exc:
            errors.append((type(exc).__name__, str(exc)))

    threads = [
        threading.Thread(
            target=worker,
            args=(managers[0], "PROJECT_A"),
        ),
        threading.Thread(
            target=worker,
            args=(managers[1], "PROJECT_B"),
        ),
    ]

    for thread in threads:
        thread.start()

    both_entered = (
        runners[0].entered.wait(5)
        and runners[1].entered.wait(5)
    )

    for runner in runners:
        runner.release.set()

    for thread in threads:
        thread.join(10)

    finished = all(not thread.is_alive() for thread in threads)

    print("BOTH_WORKSPACES_ENTERED_RUNNER:", both_entered)
    print("BOTH_THREADS_FINISHED:", finished)
    print("INDEPENDENT_WORKSPACE_RESULTS:", results)
    print("INDEPENDENT_WORKSPACE_ERRORS:", errors)

    return (
        both_entered
        and finished
        and sorted(results) == ["PATCH_READY", "PATCH_READY"]
        and not errors
    )


def test_prepare_exception_releases_registry(base):
    workspace = base / "workspace_exception"
    backups = base / "backups_exception"
    project = workspace / "PROJECT_A"

    workspace.mkdir()
    backups.mkdir()
    project.mkdir()
    (project / "sample.txt").write_text("old", encoding="utf-8")

    manager = make_manager(workspace, backups, "PROJECT_A")

    calls = {"count": 0}

    def controlled_prepare(project_name, timeout=60):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("controlled prepare exception")
        manager.pending = {"project_name": project_name}
        return {"status": "PATCH_READY"}

    manager._prepare_impl = controlled_prepare

    try:
        manager.prepare("PROJECT_A")
        first_exception_seen = False
    except RuntimeError as exc:
        first_exception_seen = (
            str(exc) == "controlled prepare exception"
        )

    try:
        second_result = manager.prepare("PROJECT_A")
        second_attempt_succeeded = (
            second_result["status"] == "PATCH_READY"
        )
    except Exception as exc:
        second_attempt_succeeded = False
        print("SECOND_PREPARE_ERROR:", type(exc).__name__, str(exc))

    print("FIRST_PREPARE_EXCEPTION_SEEN:", first_exception_seen)
    print("SECOND_PREPARE_AFTER_EXCEPTION:", second_attempt_succeeded)
    print("PREPARE_CALL_COUNT:", calls["count"])

    return (
        first_exception_seen
        and second_attempt_succeeded
        and calls["count"] == 2
    )


def main():
    with tempfile.TemporaryDirectory(
        prefix="black_workspace_candidate_"
    ) as temp:
        base = Path(temp)

        independent_ok = test_independent_workspaces(base)
        exception_ok = test_prepare_exception_releases_registry(base)

        print(
            "INDEPENDENT_WORKSPACES_TEST:",
            "PASS" if independent_ok else "FAIL",
        )
        print(
            "PREPARE_EXCEPTION_RELEASE_TEST:",
            "PASS" if exception_ok else "FAIL",
        )
        print(
            "CANDIDATE_WORKSPACE_TEST:",
            "PASS" if independent_ok and exception_ok else "FAIL",
        )


if __name__ == "__main__":
    main()
