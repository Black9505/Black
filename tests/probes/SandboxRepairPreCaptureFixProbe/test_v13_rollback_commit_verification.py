import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
    r"\repair_patch_acl_lazy_v13_candidate.py"
)

spec = importlib.util.spec_from_file_location("v13_candidate_test", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch


def run_case(rollback_commits):
    primary = KeyboardInterrupt("PRIMARY_APPLY_INTERRUPT")
    real_replace = module.os.replace
    calls = []

    with tempfile.TemporaryDirectory(prefix="v13_rollback_verify_") as temp:
        workspace = Path(temp)
        project = workspace / "project"
        project.mkdir()

        target = project / "target.txt"
        original = b"ORIGINAL-CONTENT"
        replacement = b"REPLACEMENT-CONTENT"
        target.write_bytes(original)

        def injected_replace(source, destination):
            calls.append((Path(source), Path(destination)))

            if len(calls) == 1:
                real_replace(source, destination)
                raise primary

            if len(calls) == 2:
                if rollback_commits:
                    real_replace(source, destination)
                raise OSError("ROLLBACK_REPLACE_INTERRUPTED")

            return real_replace(source, destination)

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
        ):
            try:
                repair.apply(project, patch_data, lambda *args: None)
                raise AssertionError("Expected primary interruption")
            except KeyboardInterrupt as caught:
                assert caught is primary

        notes = getattr(primary, "__notes__", [])
        content = target.read_bytes()
        incomplete = any(
            "rollback was incomplete" in note.lower()
            for note in notes
        )

        assert len(calls) == 2, f"Unexpected replace count: {len(calls)}"

        return content, original, replacement, incomplete, notes


# Case 1: rollback really commits, then os.replace reports an error.
content, original, replacement, incomplete, notes = run_case(True)

assert content == original, "Original file was not restored"
assert not incomplete, (
    "False incomplete-rollback diagnostic remains: " + repr(notes)
)

print("TEST 1: COMMITTED ROLLBACK")
print("Original content restored: PASS")
print("Committed identity verified by candidate: PASS")
print("False incomplete diagnostic absent: PASS")


# Case 2: rollback fails before commit. It must remain an error.
content, original, replacement, incomplete, notes = run_case(False)

assert content == replacement, "Unexpected target content"
assert incomplete, "Real incomplete rollback was not reported"

print()
print("TEST 2: UNCOMMITTED ROLLBACK FAILURE")
print("Replacement remains: PASS")
print("Incomplete rollback diagnostic retained: PASS")

print()
print("RESULT: V13 TARGETED REGRESSION TESTS PASSED")
