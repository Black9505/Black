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
        return {
            "success": False,
            "status": "FAILED",
            "return_code": 1,
            "output": "CONTROLLED_TEST_FAILURE",
        }


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    spec = importlib.util.spec_from_file_location(
        "auto_repair_critical_candidate",
        CANDIDATE,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    Manager = module.AutoRepairManager
    old_bytes = b"OLD_CONTENT\n"
    new_bytes = b"NEW_CONTENT\n"

    with tempfile.TemporaryDirectory(
        prefix="black_ai_critical_rollback_"
    ) as temporary:
        base = Path(temporary)
        workspace = base / "workspace"
        backup_root = base / "backups"
        project = workspace / "critical_demo"

        workspace.mkdir()
        backup_root.mkdir()
        project.mkdir()

        target = project / "sample.py"
        target.write_bytes(old_bytes)

        patch = {
            "version": RepairPatch.VERSION,
            "project": "critical_demo",
            "changes": [{
                "path": "sample.py",
                "action": "replace",
                "expected_sha256": sha256(old_bytes),
                "content": new_bytes.decode("utf-8"),
            }],
        }

        runner = ControlledRunner()
        repair_patch = RepairPatch(workspace)

        original_atomic_replace = repair_patch._atomic_replace
        atomic_calls = {"count": 0}

        def controlled_atomic_replace(target_path, data):
            atomic_calls["count"] += 1

            if atomic_calls["count"] == 2:
                raise OSError("CONTROLLED_ROLLBACK_WRITE_FAILURE")

            return original_atomic_replace(target_path, data)

        repair_patch._atomic_replace = controlled_atomic_replace

        manager = Manager(
            workspace_root=workspace,
            debugger=lambda role, prompt: json.dumps(patch),
            backup_root=backup_root,
            test_runner=runner,
            repair_patch=repair_patch,
        )

        print("STEP 1: PREPARE")
        prepared = manager.prepare("critical_demo", timeout=10)
        print("PREPARE_STATUS:", prepared.get("status"))
        assert prepared.get("status") == "PATCH_READY"
        assert target.read_bytes() == old_bytes
        print("PREPARE_SAFE: PASS")

        print("\nSTEP 2: FORCE ROLLBACK WRITE FAILURE")
        result = manager.apply_approved(
            "critical_demo",
            approved=True,
            timeout=10,
        )

        print("APPLY_STATUS:", result.get("status"))
        print("ERROR:", result.get("message", ""))
        print("ATOMIC_WRITE_CALLS:", atomic_calls["count"])

        assert result.get("status") == "CRITICAL_ROLLBACK_FAILURE"
        assert atomic_calls["count"] == 2
        print("CRITICAL_STATUS: PASS")

        print("\nSTEP 3: VERIFY LOCK PERSISTENCE")
        print("MANAGER_LOCKED:", manager.locked)
        print("LOCK_PERSISTED:", manager.lock_persisted)
        print("LOCK_FILE_EXISTS:", manager.lock_file.exists())

        assert manager.locked is True
        assert manager.lock_persisted is True
        assert manager.lock_file.is_file()

        lock_data = json.loads(manager.lock_file.read_text(encoding="utf-8"))
        assert lock_data["schema_version"] == 1
        assert lock_data["workspace"] == str(workspace)
        assert "CONTROLLED_ROLLBACK_WRITE_FAILURE" in lock_data["reason"]

        print("LOCK_JSON_VALID: PASS")
        print("LOCK_REASON_RECORDED: PASS")

        print("\nSTEP 4: VERIFY FILE STATE")
        actual = target.read_bytes()
        print("ACTUAL_SHA256:", sha256(actual))
        print("ORIGINAL_SHA256:", sha256(old_bytes))
        print("PATCHED_SHA256:", sha256(new_bytes))

        assert actual == new_bytes
        print("FILE_NOT_REPORTED_AS_RESTORED: PASS")

        print("\nSTEP 5: VERIFY RESTART BLOCK")
        restarted = Manager(
            workspace_root=workspace,
            debugger=lambda role, prompt: json.dumps(patch),
            backup_root=backup_root,
            test_runner=ControlledRunner(),
            repair_patch=RepairPatch(workspace),
        )

        print("RESTART_LOCKED:", restarted.locked)
        print("RESTART_LOCK_PERSISTED:", restarted.lock_persisted)

        assert restarted.locked is True
        assert restarted.lock_persisted is True

        try:
            restarted.prepare("critical_demo", timeout=10)
        except module.AutoRepairError as exc:
            print("PREPARE_BLOCKED_AFTER_RESTART: PASS")
            print("BLOCK_REASON:", str(exc))
        else:
            raise AssertionError("Prepare was not blocked after restart")

        print("\nCRITICAL_ROLLBACK_TEST: PASS")


if __name__ == "__main__":
    main()
