import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

module_path = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage"
    r"\repair_patch_acl_lazy_v11_experimental.py"
)

spec = importlib.util.spec_from_file_location("v11_apply_edge", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

with tempfile.TemporaryDirectory(prefix="v11_apply_rollback_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "target.txt"
    original = b"ORIGINAL-CONTENT"
    replacement = b"REPLACEMENT-CONTENT"
    target.write_bytes(original)

    original_replace = module.os.replace
    original_unlink = Path.unlink

    replace_calls = []
    cleanup_calls = []
    backup_calls = []

    primary_interrupt = KeyboardInterrupt(
        "COMMITTED_REPLACE_INTERRUPTED"
    )
    cleanup_interrupt = KeyboardInterrupt(
        "TEMP_CLEANUP_INTERRUPTED"
    )

    def replace_then_interrupt_once(source, destination):
        replace_calls.append((Path(source), Path(destination)))

        if len(replace_calls) == 1:
            original_replace(source, destination)
            raise primary_interrupt

        return original_replace(source, destination)

    def interrupt_first_temp_cleanup(path, *args, **kwargs):
        if (
            path.name.startswith(".black_repair_")
            and not cleanup_calls
        ):
            cleanup_calls.append(path)
            raise cleanup_interrupt

        return original_unlink(path, *args, **kwargs)

    patch_data = {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [
            {
                "path": "target.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(original).hexdigest(),
                "content": replacement.decode("utf-8"),
            }
        ],
    }

    repair = RepairPatch(workspace)

    def backup_callback(relative_path, target_path, original_bytes):
        backup_calls.append((relative_path, original_bytes))

    with patch.object(
        module,
        "copy_owner_group_dacl",
        lambda source, destination: None,
    ), patch.object(
        module.os,
        "replace",
        replace_then_interrupt_once,
    ), patch.object(
        Path,
        "unlink",
        interrupt_first_temp_cleanup,
    ):
        try:
            repair.apply(project, patch_data, backup_callback)
            raise AssertionError("Expected KeyboardInterrupt")
        except KeyboardInterrupt as caught:
            assert caught is primary_interrupt, (
                "Wrong interruption propagated from apply"
            )

    assert target.read_bytes() == original, (
        "Rollback did not restore original file contents"
    )

    assert len(replace_calls) == 2, (
        f"Expected commit and rollback replacements; got {len(replace_calls)}"
    )

    assert len(cleanup_calls) == 1, (
        f"Expected one injected cleanup interruption; got {len(cleanup_calls)}"
    )

    assert len(backup_calls) == 1
    assert backup_calls[0][0] == "target.txt"
    assert backup_calls[0][1] == original

    notes = getattr(primary_interrupt, "__notes__", [])
    assert any(
        "Secondary temporary-file cleanup failure" in note
        for note in notes
    ), "Cleanup interruption note missing"

    print("APPLY: original KeyboardInterrupt propagated")
    print("COMMIT: replacement was committed before interruption")
    print("ROLLBACK: original file content restored")
    print("CLEANUP: secondary interruption recorded")
    print("BACKUP: callback executed before modification")
    print("REPLACE CALLS:", len(replace_calls))
    print("RESULT: PASS")

print("TEMPORARY WORKSPACE: CLEANED")

