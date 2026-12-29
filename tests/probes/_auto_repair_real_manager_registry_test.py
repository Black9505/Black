import sys
import json
import tempfile
import threading
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
sys.path.insert(0, str(ROOT / "app" / "core"))

from auto_repair import AutoRepairManager


class FakeRunner:
    def __init__(self, barrier):
        self.barrier = barrier

    def run_tests(self, project_name, timeout=60):
        self.barrier.wait(timeout=10)
        return {
            "success": False,
            "status": "FAILED",
            "return_code": 1,
            "output": "controlled test failure",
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


def main():
    with tempfile.TemporaryDirectory(prefix="black_registry_") as temp:
        base = Path(temp)
        workspace = base / "workspace"
        backups = base / "backups"

        workspace.mkdir()
        backups.mkdir()

        for name in ("PROJECT_A", "PROJECT_B"):
            project = workspace / name
            project.mkdir()
            (project / "sample.txt").write_text("old", encoding="utf-8")

        barrier = threading.Barrier(2)
        runner = FakeRunner(barrier)

        managers = []
        for _ in range(2):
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
            managers.append(manager)

        results = []
        errors = []

        def worker(manager, project):
            try:
                result = manager.prepare(project)
                results.append((project, result["status"]))
            except Exception as exc:
                errors.append((project, type(exc).__name__, str(exc)))

        threads = [
            threading.Thread(target=worker, args=(managers[0], "PROJECT_A")),
            threading.Thread(target=worker, args=(managers[1], "PROJECT_B")),
        ]

        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)

        print("THREADS_FINISHED:", all(not t.is_alive() for t in threads))
        print("RESULTS:", sorted(results))
        print("ERRORS:", errors)
        print("MANAGER_A_PENDING:", managers[0].pending is not None)
        print("MANAGER_B_PENDING:", managers[1].pending is not None)

        reproduced = (
            len(results) == 2
            and all(status == "PATCH_READY" for _, status in results)
        )
        print("REAL_MANAGER_CROSS_INSTANCE_RACE_REPRODUCED:", reproduced)


if __name__ == "__main__":
    main()
