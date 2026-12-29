import os
import uuid
import hashlib
import tempfile
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

MODULE_PATH = Path(__file__).with_name("repair_patch_acl_lazy_v4_localfree_experimental.py")
spec = spec_from_file_location("repair_patch_experimental", MODULE_PATH)
module = module_from_spec(spec)
spec.loader.exec_module(module)

base = Path(__file__).resolve().parent
workspace = base / f"ExternalTamperWorkspace_{uuid.uuid4().hex}"
project = workspace / "TamperProject"
project.mkdir(parents=True)

first = project / "first.txt"
second = project / "second.txt"

first_original = b"FIRST-ORIGINAL"
second_original = b"SECOND-ORIGINAL"
first_new = "FIRST-NEW"
second_new = "SECOND-NEW"
external_content = b"EXTERNAL-UNAUTHORIZED-CHANGE"

first.write_bytes(first_original)
second.write_bytes(second_original)

def digest(data):
    return hashlib.sha256(data).hexdigest()

first_hash = digest(first_original)
second_hash = digest(second_original)

first_identity_before = module.RepairPatch._file_identity(first)
second_identity_before = module.RepairPatch._file_identity(second)

backup_calls = []
tamper_done = []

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

def backup_callback(relative_path, target_path, original_bytes):
    backup_calls.append(relative_path)

repair = module.RepairPatch(workspace)
real_replace = os.replace

def injected_replace(source, destination):
    destination = Path(destination)

    if destination == second and not tamper_done:
        # Первый файл уже заменён RepairPatch.
        # Имитируем внешнюю подмену до начала rollback.
        fd, temp_name = tempfile.mkstemp(
            prefix=".external_tamper_",
            suffix=".tmp",
            dir=str(first.parent),
        )

        with os.fdopen(fd, "wb") as stream:
            stream.write(external_content)
            stream.flush()
            os.fsync(stream.fileno())

        real_replace(temp_name, first)
        tamper_done.append(True)

        raise PermissionError(
            13,
            "Injected second-file replacement failure after external tampering",
        )

    return real_replace(source, destination)

print("=== REPAIRPATCH EXTERNAL TAMPER SAFETY TEST ===")
print("Workspace:", workspace)
print("Production module modified: NO")
print("Experimental module modified: NO")

apply_error = None
os.replace = injected_replace

try:
    repair.apply(project, patch, backup_callback)
except module.PatchApplyError as exc:
    apply_error = exc
finally:
    os.replace = real_replace

if apply_error is None:
    raise AssertionError("Expected rollback safety error")

print("\n=== EXPECTED SAFETY ERROR ===")
print(str(apply_error))

checks = {
    "CRITICAL INCOMPLETE ROLLBACK REPORTED":
        "CRITICAL: rollback was incomplete" in str(apply_error),

    "EXTERNAL FIRST-FILE CONTENT PRESERVED":
        first.read_bytes() == external_content,

    "SECOND ORIGINAL CONTENT PRESERVED":
        second.read_bytes() == second_original,

    "SECOND ORIGINAL HASH PRESERVED":
        hashlib.sha256(second.read_bytes()).hexdigest() == second_hash,

    "FIRST IDENTITY DIFFERS FROM ORIGINAL":
        module.RepairPatch._file_identity(first) != first_identity_before,

    "SECOND IDENTITY UNCHANGED":
        module.RepairPatch._file_identity(second) == second_identity_before,

    "EXTERNAL TAMPERING WAS PERFORMED":
        len(tamper_done) == 1,

    "BACKUPS COMPLETED":
        backup_calls == ["first.txt", "second.txt"],

    "NO REPAIR TEMP FILES LEFT":
        not list(project.glob(".black_repair_*.tmp")),

    "NO EXTERNAL TEMP FILES LEFT":
        not list(project.glob(".external_tamper_*.tmp")),
}

print("\n=== SAFETY VERIFICATION ===")

for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")

print("\nFirst final content:", first.read_bytes())
print("Second final content:", second.read_bytes())
print("First identity before:", first_identity_before)
print("First identity after:", module.RepairPatch._file_identity(first))
print("Second identity before:", second_identity_before)
print("Second identity after:", module.RepairPatch._file_identity(second))

if not all(checks.values()):
    raise AssertionError("External tamper safety test failed")

print("\nRESULT: PASS — EXTERNAL CHANGE PROTECTED")
