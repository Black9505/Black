import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

module_path = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage"
    r"\repair_patch_acl_lazy_v12_experimental.py"
)

spec = importlib.util.spec_from_file_location("v11_directory_oserror_audit", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

with tempfile.TemporaryDirectory(prefix="v11_directory_oserror_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "existing.txt"
    original = b"ORIGINAL"
    target.write_bytes(original)

    primary = PermissionError("PRIMARY_REPLACEMENT_FAILURE")
    cleanup = PermissionError("DIRECTORY_RMDIR_DENIED")

    real_rmdir = Path.rmdir
    rmdir_calls = []

    def fail_acl_copy(source, destination):
        raise primary

    def deny_directory_cleanup(path):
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

    with patch.object(
        module,
        "copy_owner_group_dacl",
        side_effect=fail_acl_copy,
    ), patch.object(
        Path,
        "rmdir",
        deny_directory_cleanup,
    ):
        try:
            repair.apply(
                project,
                patch_data,
                lambda relative_path, target_path, original_bytes: None,
            )
            raise AssertionError("Expected patch failure")
        except module.PatchApplyError as caught:
            message = str(caught)
            print("RAISED:", type(caught).__name__)
            print("MESSAGE:", message)

    assert target.read_bytes() == original
    assert not (project / "newdir" / "new.txt").exists()
    assert (project / "newdir").is_dir()
    assert len(rmdir_calls) == 1

    print("ORIGINAL FILE: PRESERVED")
    print("CREATED FILE: REMOVED")
    print("CREATED DIRECTORY: LEFT BEHIND")
    assert "DIRECTORY_RMDIR_DENIED" in message
    assert "rollback completed" not in message.lower()

    print("CLEANUP ERROR: RECORDED")
    print("ROLLBACK COMPLETED CLAIM: ABSENT")
    print("RESULT: V12 DIRECTORY CLEANUP AUDIT PASSED")

print("TEMPORARY WORKSPACE: CLEANED")
