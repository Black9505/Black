import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

SANDBOX = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)
MODULE_PATH = SANDBOX / "repair_patch_acl_lazy_v15_candidate.py"

spec = importlib.util.spec_from_file_location(
    "v14_cleanup_keyboardinterrupt_probe",
    MODULE_PATH,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

original = b"ORIGINAL-CONTENT"
replacement = b"REPLACEMENT-CONTENT"

replace_error = OSError("INJECTED_REPLACE_FAILURE_BEFORE_COMMIT")
cleanup_interrupt = KeyboardInterrupt(
    "INJECTED_CLEANUP_KEYBOARDINTERRUPT"
)

replace_calls = 0
unlink_interrupts = 0
leftover_temp = None
caught_interrupt = None

real_unlink = Path.unlink


def injected_replace(source, destination):
    global replace_calls
    replace_calls += 1
    raise replace_error


def injected_unlink(path, missing_ok=False):
    global unlink_interrupts, leftover_temp

    path = Path(path)

    if (
        path.name.startswith(".black_repair_")
        and path.name.endswith(".tmp")
        and unlink_interrupts == 0
    ):
        unlink_interrupts += 1
        leftover_temp = path
        raise cleanup_interrupt

    return real_unlink(path, missing_ok=missing_ok)


def make_patch(project):
    return {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [{
            "path": "target.txt",
            "action": "replace",
            "expected_sha256": hashlib.sha256(original).hexdigest(),
            "content": replacement.decode("utf-8"),
        }],
    }


with tempfile.TemporaryDirectory(prefix="v14_cleanup_ki_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "target.txt"
    target.write_bytes(original)

    repair = RepairPatch(workspace)

    with (
        patch.object(
            module,
            "copy_owner_group_dacl",
            lambda source, destination: None,
        ),
        patch.object(module.os, "replace", injected_replace),
        patch.object(Path, "unlink", injected_unlink),
    ):
        try:
            repair.apply(
                project,
                make_patch(project),
                lambda *args: None,
            )
        except KeyboardInterrupt as caught:
            caught_interrupt = caught
        else:
            raise AssertionError(
                "Expected cleanup KeyboardInterrupt was not propagated"
            )

    actual = target.read_bytes()
    notes = getattr(cleanup_interrupt, "__notes__", [])
    cause = cleanup_interrupt.__cause__

    checks = {
        "replace_called_once": replace_calls == 1,
        "cleanup_interrupt_injected_once": unlink_interrupts == 1,
        "same_keyboardinterrupt_object": caught_interrupt is cleanup_interrupt,
        "original_target_preserved": actual == original,
        "cause_is_injected_replace_error": cause is replace_error,
        "primary_error_note_preserved": any(
            "Primary operation also failed" in note
            and "INJECTED_REPLACE_FAILURE_BEFORE_COMMIT" in note
            for note in notes
        ),
        "temporary_file_was_left_for_cleanup": (
            leftover_temp is not None and leftover_temp.exists()
        ),
    }

    print("========== V14 CLEANUP KEYBOARDINTERRUPT ==========")
    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    print("replace_calls:", replace_calls)
    print("unlink_interrupts:", unlink_interrupts)
    print("target_sha256:", hashlib.sha256(actual).hexdigest())
    print("exception_cause:", repr(cause))
    print("exception_notes:", notes)
    print("leftover_temp:", str(leftover_temp) if leftover_temp else None)

    if leftover_temp is not None and leftover_temp.exists():
        real_unlink(leftover_temp, missing_ok=True)

    temp_clean = leftover_temp is None or not leftover_temp.exists()
    print("test_temp_removed:", temp_clean)

    if not all(checks.values()) or not temp_clean:
        raise SystemExit(1)

print("V14 CLEANUP KEYBOARDINTERRUPT TEST: PASS")