import os
import uuid
import hashlib
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

MODULE_PATH = Path(__file__).with_name("repair_patch_acl_lazy_v4_localfree_experimental.py")
spec = spec_from_file_location("repair_patch_experimental", MODULE_PATH)
module = module_from_spec(spec)
spec.loader.exec_module(module)

base = Path(__file__).resolve().parent
workspace = base / f"ApplyIntegrationWorkspace_{uuid.uuid4().hex}"
project = workspace / "IntegrationProject"
project.mkdir(parents=True)

first = project / "first.txt"
second = project / "second.txt"

first_original = b"FIRST-ORIGINAL-CONTENT"
second_original = b"SECOND-ORIGINAL-CONTENT"

first_new = "FIRST-NEW-CONTENT"
second_new = "SECOND-NEW-CONTENT"

first.write_bytes(first_original)
second.write_bytes(second_original)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def file_hash(path):
    return digest(path.read_bytes())

first_hash = file_hash(first)
second_hash = file_hash(second)

first_identity_before = module.RepairPatch._file_identity(first)
second_identity_before = module.RepairPatch._file_identity(second)

backup_calls = []
injected_failures = []

def backup_callback(relative_path, target_path, original_bytes):
    # Все резервные копии должны создаваться до первой записи.
    if first.read_bytes() != first_original:
        raise AssertionError("First file changed before all backups completed")
    if second.read_bytes() != second_original:
        raise AssertionError("Second file changed before all backups completed")

    backup_calls.append(relative_path)

    expected = {
        "first.txt": first_original,
        "second.txt": second_original,
    }

    if original_bytes != expected[relative_path]:
        raise AssertionError(f"Incorrect backup bytes: {relative_path}")

patch = {
    "version": 1,
    "project": project.name,
    "changes": [
        {
            "path": "first.txt",
            "action": "replace",
            "expected_sha256": first_hash,
            "content": first_new,
        },
        {
            "path": "second.txt",
            "action": "replace",
            "expected_sha256": second_hash,
            "content": second_new,
        },
    ],
}

repair = module.RepairPatch(workspace)

real_replace = os.replace

def injected_replace(source, destination):
    destination = Path(destination)

    if destination == second and not injected_failures:
        injected_failures.append(str(destination))
        raise PermissionError(13, "Injected second-file replacement failure")

    return real_replace(source, destination)

print("=== REAL REPAIRPATCH APPLY INTEGRATION TEST ===")
print("Workspace:", workspace)
print("Project:", project)
print("Production module modified: NO")
print("Experimental module modified: NO")

apply_error = None
os.replace = injected_replace

try:
    repair.apply(
        project,
        patch,
        backup_callback,
    )
except module.PatchApplyError as exc:
    apply_error = exc
finally:
    os.replace = real_replace

print("\n=== APPLY RESULT ===")

if apply_error is None:
    raise AssertionError("Expected PatchApplyError, but apply succeeded")

print("EXPECTED APPLY ERROR:", str(apply_error))

if "rollback completed" not in str(apply_error).lower():
    raise AssertionError("Rollback was not reported as completed")

print("\n=== ROLLBACK VERIFICATION ===")

checks = {
    "FIRST ORIGINAL CONTENT RESTORED":
        first.read_bytes() == first_original,

    "SECOND ORIGINAL CONTENT PRESERVED":
        second.read_bytes() == second_original,

    "FIRST ORIGINAL SHA256 RESTORED":
        file_hash(first) == first_hash,

    "SECOND ORIGINAL SHA256 PRESERVED":
        file_hash(second) == second_hash,

    "FIRST FILE IDENTITY CHANGED BY RESTORE":
        module.RepairPatch._file_identity(first) != first_identity_before,

    "SECOND FILE IDENTITY UNCHANGED":
        module.RepairPatch._file_identity(second) == second_identity_before,

    "BOTH BACKUPS COMPLETED BEFORE WRITES":
        backup_calls == ["first.txt", "second.txt"],

    "SECOND REPLACEMENT FAILURE INJECTED":
        len(injected_failures) == 1,

    "NO ATOMIC TEMP FILES LEFT":
        not list(project.glob(".black_repair_*.tmp")),
}

for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")

print("\nFirst final content:", first.read_bytes().decode("ascii"))
print("Second final content:", second.read_bytes().decode("ascii"))
print("First identity before:", first_identity_before)
print("First identity after:", module.RepairPatch._file_identity(first))
print("Second identity before:", second_identity_before)
print("Second identity after:", module.RepairPatch._file_identity(second))
print("Backup calls:", backup_calls)

if not all(checks.values()):
    raise AssertionError("RepairPatch integration test failed")

print("\nRESULT: PASS — REAL APPLY ROLLBACK")
