import hashlib
import importlib.util
import os
import tempfile
from pathlib import Path

BASE = Path(__file__).parent
MODULE_PATH = BASE / "repair_patch_acl_lazy_v20_candidate.py"

spec = importlib.util.spec_from_file_location(
    "v20_replace_toctou_probe_candidate",
    MODULE_PATH,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

original_replace = os.replace
original_acl_copy = module.copy_owner_group_dacl

original_data = b"ORIGINAL_OWNER_DATA"
replacement_text = "PATCH_REPLACEMENT_DATA"
replacement_data = replacement_text.encode("utf-8")
foreign_data = b"FOREIGN_EXTERNAL_DATA"

with tempfile.TemporaryDirectory(prefix="v20_replace_race_") as temp:
    workspace = Path(temp)
    project = workspace / "project"
    project.mkdir()

    target = project / "important.txt"
    target.write_bytes(original_data)

    original_identity = (
        target.stat().st_dev,
        target.stat().st_ino,
    )

    patch = {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [
            {
                "path": "important.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    original_data
                ).hexdigest(),
                "content": replacement_text,
            }
        ],
    }

    injected = False

    def intercept_replace(source, destination):
        global injected

        destination_path = Path(destination)

        if destination_path == target and not injected:
            injected = True

            target.unlink()
            target.write_bytes(foreign_data)

            foreign_identity = (
                target.stat().st_dev,
                target.stat().st_ino,
            )

            print("RACE INJECTED")
            print("Original identity:", original_identity)
            print("Foreign identity:", foreign_identity)
            print("Foreign data installed:", target.read_bytes())

        return original_replace(source, destination)

    module.copy_owner_group_dacl = lambda source, destination: None
    module.os.replace = intercept_replace

    try:
        repair = RepairPatch(workspace)

        result = repair.apply(
            project,
            patch,
            lambda relative, path, data: None,
        )

        final_data = target.read_bytes()

        print("\nAPPLY RESULT:", result)
        print("FINAL DATA:", final_data)
        print("FOREIGN DATA PRESERVED:", final_data == foreign_data)
        print("PATCH DATA INSTALLED:", final_data == replacement_data)

        if injected and final_data == replacement_data:
            print("\nVULNERABILITY CONFIRMED:")
            print("os.replace overwrote the externally substituted file.")
        elif final_data == foreign_data:
            print("\nPASS:")
            print("The externally substituted file was preserved.")
        else:
            print("\nINCONCLUSIVE:")
            print("Unexpected final file state.")

    finally:
        module.os.replace = original_replace
        module.copy_owner_group_dacl = original_acl_copy

print("\nPROBE COMPLETE")
