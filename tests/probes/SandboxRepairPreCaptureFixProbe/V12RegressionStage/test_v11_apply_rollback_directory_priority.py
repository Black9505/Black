import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

module_path = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage"
    r"\repair_patch_acl_lazy_v11_experimental.py"
)

spec = importlib.util.spec_from_file_location("v11_directory_priority", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

with tempfile.TemporaryDirectory(prefix="v11_directory_priority_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "existing.txt"
    original = b"ORIGINAL"
    target.write_bytes(original)

    primary = PermissionError("PRIMARY_REPLACEMENT_FAILURE")
    cleanup = KeyboardInterrupt("DIRECTORY_CLEANUP_INTERRUPTED")

    backup_calls = []
    rmdir_calls = []
    real_rmdir = Path.rmdir

    def fail_acl_copy(source, destination):
        raise primary

    def interrupt_directory_cleanup(path):
        if path.name == "newdir":
            rmdir_calls.append(path)
            raise cleanup
        return real_rmdir(path)

    patch_data = {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [
            {
                "path": "newdir/new.txt",
                "action": "create",
                "expected_sha256": None,
                "content": "CREATED",
            },
            {
                "path": "existing.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(original).hexdigest(),
                "content": "REPLACED",
            },
        ],
    }

    repair = RepairPatch(workspace)

    def backup_callback(relative_path, target_path, original_bytes):
        backup_calls.append((relative_path, original_bytes))

    with patch.object(
        module,
        "copy_owner_group_dacl",
        side_effect=fail_acl_copy,
    ), patch.object(
        Path,
        "rmdir",
        interrupt_directory_cleanup,
    ):
        try:
            repair.apply(project, patch_data, backup_callback)
            raise AssertionError("Expected rollback cleanup interruption")
        except KeyboardInterrupt as caught:
            assert caught is cleanup, "Wrong interruption propagated"
            assert caught.__cause__ is primary, "Primary error missing from cause"

            notes = getattr(caught, "__notes__", [])
            assert any(
                "CRITICAL: rollback was incomplete" in note
                for note in notes
            ), "Incomplete rollback note missing"

    assert target.read_bytes() == original
    assert not (project / "newdir" / "new.txt").exists()
    assert (project / "newdir").is_dir()
    assert len(rmdir_calls) == 1
    assert len(backup_calls) == 2

    print("PRIMARY: PermissionError preserved as cause")
    print("ROLLBACK: created file removed")
    print("DIRECTORY: cleanup interruption propagated")
    print("NOTES: incomplete rollback recorded")
    print("EXISTING FILE: original content preserved")
    print("RESULT: PASS")

print("TEMPORARY WORKSPACE: CLEANED")
