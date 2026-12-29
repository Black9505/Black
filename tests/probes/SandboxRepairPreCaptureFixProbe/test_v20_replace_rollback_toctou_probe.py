import hashlib
import importlib.util
import os
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM")
SANDBOX = ROOT / "tests" / "SandboxRepairPreCaptureFixProbe"
CANDIDATE = SANDBOX / "repair_patch_acl_lazy_v20_candidate.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_v20_rollback_toctou_probe",
    CANDIDATE,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

original_data = b"ORIGINAL_OWNER_DATA"
trigger_original = b"TRIGGER_ORIGINAL_DATA"
foreign_data = b"FOREIGN_EXTERNAL_DATA"

with tempfile.TemporaryDirectory(prefix="v20_rollback_toctou_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    first = project / "first.txt"
    trigger = project / "trigger.txt"

    first.write_bytes(original_data)
    trigger.write_bytes(trigger_original)

    repair = module.RepairPatch(workspace)
    original_identity = repair._file_identity(first)

    patch = {
        "version": repair.VERSION,
        "project": project.name,
        "changes": [
            {
                "path": "first.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    original_data
                ).hexdigest(),
                "content": "PATCH_REPLACEMENT_DATA",
            },
            {
                "path": "trigger.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    trigger_original
                ).hexdigest(),
                "content": "TRIGGER_PATCH_DATA",
            },
        ],
    }

    real_replace = os.replace

    state = {
        "trigger_failed": False,
        "rollback_race_injected": False,
    }

    def intercept_replace(source, destination):
        destination_path = Path(destination)

        if (
            destination_path == trigger
            and not state["trigger_failed"]
        ):
            state["trigger_failed"] = True
            print("\nTRIGGER FAILURE INJECTED")
            raise OSError("Injected failure on second target")

        if (
            destination_path == first
            and state["trigger_failed"]
            and not state["rollback_race_injected"]
        ):
            state["rollback_race_injected"] = True

            first.unlink()
            first.write_bytes(foreign_data)

            print("\nROLLBACK RACE INJECTED")
            print("Original identity:", original_identity)
            print(
                "Foreign identity:",
                repair._file_identity(first),
            )
            print("Foreign data installed:", first.read_bytes())

        return real_replace(source, destination)

    module.os.replace = intercept_replace
    module.copy_owner_group_dacl = lambda source, destination: None

    caught = None

    try:
        repair.apply(
            project,
            patch,
            lambda *args: None,
        )
    except BaseException as exc:
        caught = exc
        print("\nAPPLY EXCEPTION:", type(exc).__name__)
        print("EXCEPTION TEXT:", str(exc))
    finally:
        module.os.replace = real_replace

    final_data = first.read_bytes()

    print("\n=== FINAL RESULT ===")
    print("FINAL FIRST DATA:", final_data)
    print("FOREIGN DATA PRESERVED:", final_data == foreign_data)
    print("ORIGINAL DATA RESTORED:", final_data == original_data)
    print("TRIGGER FAILURE INJECTED:", state["trigger_failed"])
    print("ROLLBACK RACE INJECTED:", state["rollback_race_injected"])
    print("APPLY RAISED EXCEPTION:", caught is not None)

    if state["rollback_race_injected"] and final_data == original_data:
        print("\nVULNERABILITY CONFIRMED DURING ROLLBACK")
        print("Rollback overwrote the externally substituted file.")
    elif state["rollback_race_injected"] and final_data == foreign_data:
        print("\nFOREIGN FILE PRESERVED")
        print("This rollback race did not overwrite the foreign file.")
    else:
        print("\nPROBE INCOMPLETE")
        print("The injection sequence did not reach the expected state.")
