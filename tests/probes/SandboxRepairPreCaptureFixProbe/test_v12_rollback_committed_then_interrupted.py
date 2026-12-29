import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
    r"\repair_patch_acl_lazy_v12_experimental.py"
)

spec = importlib.util.spec_from_file_location("v12_rollback_commit_probe", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

primary_interrupt = KeyboardInterrupt("PRIMARY_APPLY_INTERRUPT")
rollback_interrupt = OSError("ROLLBACK_REPLACE_INTERRUPTED_AFTER_COMMIT")

with tempfile.TemporaryDirectory(prefix="v12_rollback_commit_probe_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "target.txt"
    original = b"ORIGINAL-CONTENT"
    replacement = b"REPLACEMENT-CONTENT"
    target.write_bytes(original)

    real_replace = module.os.replace
    replace_calls = []

    def replace_then_interrupt(source, destination):
        replace_calls.append((Path(source), Path(destination)))
        real_replace(source, destination)

        if len(replace_calls) == 1:
            raise primary_interrupt

        if len(replace_calls) == 2:
            raise rollback_interrupt

    patch_data = {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [{
            "path": "target.txt",
            "action": "replace",
            "expected_sha256": hashlib.sha256(original).hexdigest(),
            "content": replacement.decode("utf-8"),
        }],
    }

    repair = RepairPatch(workspace)

    with patch.object(
        module, "copy_owner_group_dacl",
        lambda source, destination: None,
    ), patch.object(
        module.os, "replace", replace_then_interrupt,
    ):
        try:
            repair.apply(project, patch_data, lambda *args: None)
            raise AssertionError("Expected primary KeyboardInterrupt")
        except KeyboardInterrupt as caught:
            assert caught is primary_interrupt, (
                "Primary interruption was not preserved"
            )

    actual = target.read_bytes()
    notes = getattr(primary_interrupt, "__notes__", [])

    print("OS.REPLACE CALLS:", len(replace_calls))
    print("TARGET RESTORED:", actual == original)
    print("TARGET CONTENT:", actual)
    print("PRIMARY INTERRUPT PRESERVED:", True)
    print("EXCEPTION NOTES:")
    for note in notes:
        print(" -", note)

    incomplete = any(
        "rollback was incomplete" in note.lower()
        for note in notes
    )

    print("FALSE INCOMPLETE ROLLBACK FLAG:", actual == original and incomplete)

    assert len(replace_calls) == 2, (
        f"Expected 2 replace calls, got {len(replace_calls)}"
    )
    assert actual == original, "Original content was not restored"

    if incomplete:
        print("RESULT: POTENTIAL V12 DEFECT REPRODUCED")
    else:
        print("RESULT: FALSE INCOMPLETE FLAG NOT REPRODUCED")
