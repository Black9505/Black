import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
    r"\repair_patch_acl_lazy_v13_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "v13_post_commit_interrupt_probe", MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

primary_verification_interrupt = KeyboardInterrupt(
    "POST_COMMIT_SNAPSHOT_INTERRUPTED"
)

with tempfile.TemporaryDirectory(prefix="v13_post_commit_probe_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "target.txt"
    original = b"ORIGINAL-CONTENT"
    replacement = b"REPLACEMENT-CONTENT"
    target.write_bytes(original)

    real_replace = module.os.replace
    real_snapshot = RepairPatch._file_snapshot

    replace_calls = []
    snapshot_interrupt_injected = False
    committed = False

    def injected_replace(source, destination):
        global committed
        replace_calls.append((Path(source), Path(destination)))

        real_replace(source, destination)

        if len(replace_calls) == 1:
            committed = True
            raise OSError("OS_REPLACE_REPORTED_ERROR_AFTER_COMMIT")

        return None

    def injected_snapshot(path):
        global snapshot_interrupt_injected

        path = Path(path)

        if (
            committed
            and path == target
            and not snapshot_interrupt_injected
        ):
            snapshot_interrupt_injected = True
            raise primary_verification_interrupt

        return real_snapshot(path)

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
        module.os, "replace", injected_replace,
    ), patch.object(
        RepairPatch, "_file_snapshot", staticmethod(injected_snapshot),
    ):
        try:
            repair.apply(project, patch_data, lambda *args: None)
            raise AssertionError("Expected verification interruption")
        except KeyboardInterrupt as caught:
            primary_caught = caught is primary_verification_interrupt

    actual = target.read_bytes()
    notes = getattr(primary_verification_interrupt, "__notes__", [])

    incomplete = any(
        "rollback was incomplete" in note.lower()
        for note in notes
    )

    refusal = any(
        "refusing unsafe rollback" in note.lower()
        for note in notes
    )

    print("=== POST-COMMIT VERIFICATION INTERRUPTION ===")
    print("REPLACE CALLS:", len(replace_calls))
    print("COMMIT OCCURRED:", committed)
    print("SNAPSHOT INTERRUPT INJECTED:", snapshot_interrupt_injected)
    print("PRIMARY INTERRUPT PRESERVED:", primary_caught)
    print("TARGET CONTAINS REPLACEMENT:", actual == replacement)
    print("TARGET CONTAINS ORIGINAL:", actual == original)
    print("INCOMPLETE ROLLBACK REPORTED:", incomplete)
    print("UNSAFE ROLLBACK REFUSED:", refusal)

    print("\nEXCEPTION NOTES:")
    for note in notes:
        print("-", note)

    assert len(replace_calls) == 1
    assert committed
    assert snapshot_interrupt_injected
    assert primary_caught
    assert actual == replacement
    assert incomplete
    assert refusal

    print("\nRESULT: SAFE REFUSAL UNDER UNVERIFIED COMMIT PASSED")
