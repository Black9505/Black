import os
import sys
import uuid
import hashlib
import tempfile
import shutil
import importlib.util
from pathlib import Path

BASE = Path(__file__).resolve().parent
MODULE_PATH = BASE / "repair_patch_acl_lazy_v12_experimental.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_v12_cleanup_test", MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

def check(label, condition):
    print(f"{label}: {'PASS' if condition else 'FAIL'}")
    if not condition:
        raise AssertionError(label)

print("=== V12 TEST 1: DIRECTORY CLEANUP INTERRUPTION ===")

workspace = Path(tempfile.mkdtemp(prefix="V12_Dir_", dir=BASE))
project = workspace / "Project"
project.mkdir()

second = project / "second.txt"
second_original = b"SECOND-ORIGINAL"
second.write_bytes(second_original)

new_target = project / "newdir" / "new.txt"
new_directory = new_target.parent

patch = {
    "version": 1,
    "project": project.name,
    "changes": [
        {
            "path": "newdir/new.txt",
            "action": "create",
            "expected_sha256": None,
            "content": "NEW-FILE",
        },
        {
            "path": "second.txt",
            "action": "replace",
            "expected_sha256": hashlib.sha256(second_original).hexdigest(),
            "content": "SECOND-NEW",
        },
    ],
}

backup_calls = []
def backup_callback(relative_path, target_path, original_bytes):
    backup_calls.append(relative_path)

real_replace = os.replace
real_rmdir = Path.rmdir
replace_injected = []
rmdir_injected = []

def injected_replace(source, destination):
    destination = Path(destination)
    if destination == second and not replace_injected:
        replace_injected.append(str(destination))
        raise PermissionError(13, "Injected replacement failure")
    return real_replace(source, destination)

def injected_rmdir(path):
    path = Path(path)
    if path == new_directory and not rmdir_injected:
        rmdir_injected.append(str(path))
        raise KeyboardInterrupt("Injected directory cleanup interruption")
    return real_rmdir(path)

caught = None
os.replace = injected_replace
Path.rmdir = injected_rmdir

try:
    repair = module.RepairPatch(workspace)
    repair.apply(project, patch, backup_callback)
except BaseException as exc:
    caught = exc
finally:
    os.replace = real_replace
    Path.rmdir = real_rmdir

notes = getattr(caught, "__notes__", []) if caught else []
print("Caught:", repr(caught))
print("Exception notes:", notes)
print("Backup calls:", backup_calls)

check("KeyboardInterrupt propagated", isinstance(caught, KeyboardInterrupt))
check("Replacement failure injected", len(replace_injected) == 1)
check("Directory cleanup interruption injected", len(rmdir_injected) == 1)
check("Original second file preserved", second.read_bytes() == second_original)
check("Created file rolled back", not new_target.exists())
check("Directory remains after injected cleanup failure", new_directory.is_dir())
check(
    "Cleanup failure recorded in exception notes",
    any("directory" in note.lower() and "KeyboardInterrupt" in note
        for note in notes),
)

shutil.rmtree(workspace, ignore_errors=True)

print("\n=== V12 TEST 2: TEMPORARY FILE CLEANUP INTERRUPTION ===")

workspace = Path(tempfile.mkdtemp(prefix="V12_Temp_", dir=BASE))
target = workspace / "target.txt"
target.write_bytes(b"ORIGINAL")

real_acl_copy = module.copy_owner_group_dacl
real_unlink = Path.unlink
unlink_injected = []

def injected_acl_copy(*args, **kwargs):
    raise PermissionError(13, "Injected ACL copy failure")

def injected_unlink(path, *args, **kwargs):
    path = Path(path)
    if path.name.startswith(".black_repair_") and path.name.endswith(".tmp"):
        if not unlink_injected:
            unlink_injected.append(str(path))
            raise KeyboardInterrupt("Injected temporary cleanup interruption")
    return real_unlink(path, *args, **kwargs)

caught = None
module.copy_owner_group_dacl = injected_acl_copy
Path.unlink = injected_unlink

try:
    module.RepairPatch._atomic_replace(target, b"NEW-CONTENT")
except BaseException as exc:
    caught = exc
finally:
    module.copy_owner_group_dacl = real_acl_copy
    Path.unlink = real_unlink

notes = getattr(caught, "__notes__", []) if caught else []
temporary_files = list(workspace.glob(".black_repair_*.tmp"))

print("Caught:", repr(caught))
print("Exception notes:", notes)
print("Temporary files left by injected failure:", [p.name for p in temporary_files])

check("KeyboardInterrupt propagated", isinstance(caught, KeyboardInterrupt))
check("Temporary cleanup interruption injected", len(unlink_injected) == 1)
check("Original target preserved", target.read_bytes() == b"ORIGINAL")
check("Temporary file remains because cleanup was interrupted", len(temporary_files) == 1)
check(
    "Primary ACL failure recorded in exception notes",
    any("Primary operation also failed" in note and "PermissionError" in note
        for note in notes),
)

# Remove the intentionally stranded temporary file after restoring Path.unlink.
for path in temporary_files:
    path.unlink(missing_ok=True)

shutil.rmtree(workspace, ignore_errors=True)

print("\nRESULT: BOTH V12 TARGETED TESTS PASSED")
