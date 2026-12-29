import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CORE = ROOT / "app" / "core"
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"

sys.path.insert(0, str(CORE))

from repair_patch import RepairPatch


class ControlledRunner:
    def __init__(self):
        self.calls = 0

    def run_tests(self, project_name, timeout=60):
        self.calls += 1

        if self.calls == 1:
            return {
                "success": False,
                "status": "FAILED",
                "return_code": 1,
                "output": "Controlled initial failure",
            }

        if self.calls == 2:
            raise RuntimeError("CONTROLLED_RUNNER_EXCEPTION")

        raise AssertionError("Unexpected extra test-runner call")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    spec = importlib.util.spec_from_file_location(
        "auto_repair_registry_candidate",
        CANDIDATE,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    Manager = module.AutoRepairManager

    old_bytes = b"OLD_CONTENT\n"
    new_text = "NEW_CONTENT\n"

    with tempfile.TemporaryDirectory(
        prefix="black_ai_runner_rollback_"
    ) as temporary:
        base = Path(temporary)
        workspace = base / "workspace"
        backup_root = base / "backups"
        project = workspace / "rollback_demo"

        workspace.mkdir()
        backup_root.mkdir()
        project.mkdir()

        target = project / "sample.py"
        target.write_bytes(old_bytes)

        patch = {
            "version": RepairPatch.VERSION,
            "project": "rollback_demo",
            "changes": [
                {
                    "path": "sample.py",
                    "action": "replace",
                    "expected_sha256": sha256(old_bytes),
                    "content": new_text,
                }
            ],
        }

        runner = ControlledRunner()

        manager = Manager(
            workspace_root=workspace,
            debugger=lambda role, prompt: json.dumps(patch),
            backup_root=backup_root,
            test_runner=runner,
            repair_patch=RepairPatch(workspace),
        )

        print("STEP 1: PREPARE")
        prepared = manager.prepare("rollback_demo", timeout=10)
        print("PREPARE_STATUS:", prepared.get("status"))

        assert prepared.get("status") == "PATCH_READY"
        assert target.read_bytes() == old_bytes
        assert manager.pending is not None
        print("PATCH_READY_WITHOUT_FILE_CHANGE: PASS")

        print("\nSTEP 2: APPLY AND FORCE RUNNER EXCEPTION")
        result = manager.apply_approved(
            "rollback_demo",
            approved=True,
            timeout=10,
        )

        print("APPLY_STATUS:", result.get("status"))
        print("MESSAGE:", result.get("message", ""))

        assert runner.calls == 2
        assert result.get("status") == "ROLLED_BACK"
        print("RUNNER_EXCEPTION_ROUTED_TO_ROLLBACK: PASS")

        print("\nSTEP 3: VERIFY REAL FILE CONTENT")
        actual = target.read_bytes()
        print("RESTORED_SHA256:", sha256(actual))
        print("ORIGINAL_SHA256:", sha256(old_bytes))

        assert actual == old_bytes
        print("FILE_RESTORED_BYTE_FOR_BYTE: PASS")

        print("\nSTEP 4: VERIFY MANAGER STATE")
        print("PENDING_CLEARED:", manager.pending is None)
        print("MANAGER_LOCKED:", manager.locked)
        print("RUNNER_CALLS:", runner.calls)

        assert manager.pending is None
        assert manager.locked is False
        assert runner.calls == 2
        assert not manager.lock_file.exists()

        print("PENDING_CLEARED: PASS")
        print("MANAGER_NOT_LOCKED: PASS")
        print("NO_PERSISTENT_LOCK_FILE: PASS")

        print("\nRUNNER_ERROR_ROLLBACK_TEST: PASS")


if __name__ == "__main__":
    main()
