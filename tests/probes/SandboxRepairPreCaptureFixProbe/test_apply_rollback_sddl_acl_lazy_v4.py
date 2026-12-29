import os
import uuid
import shutil
import ctypes
from ctypes import wintypes
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

BASE = Path(__file__).resolve().parent
MODULE_PATH = BASE / "repair_patch_acl_lazy_v4_localfree_experimental.py"

spec = spec_from_file_location("repair_patch_acl_sddl_test", MODULE_PATH)
module = module_from_spec(spec)
spec.loader.exec_module(module)

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
OWNER = 0x1
GROUP = 0x2
DACL = 0x4
SECURITY_INFO = OWNER | GROUP | DACL

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
]
GetNamedSecurityInfoW.restype = wintypes.DWORD

ConvertSecurityDescriptorToStringSecurityDescriptorW = (
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
)
ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(wintypes.DWORD),
]
ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL

LocalFree = kernel32.LocalFree
LocalFree.argtypes = [ctypes.c_void_p]
LocalFree.restype = ctypes.c_void_p


def get_sddl(path):
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    string_ptr = wintypes.LPWSTR()
    string_length = wintypes.DWORD()

    result = GetNamedSecurityInfoW(
        str(path), SE_FILE_OBJECT, SECURITY_INFO,
        ctypes.byref(owner), ctypes.byref(group),
        ctypes.byref(dacl), ctypes.byref(sacl),
        ctypes.byref(descriptor),
    )
    if result != 0:
        raise OSError(result, "GetNamedSecurityInfoW failed")

    try:
        ok = ConvertSecurityDescriptorToStringSecurityDescriptorW(
            descriptor, 1, SECURITY_INFO,
            ctypes.byref(string_ptr), ctypes.byref(string_length),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            return string_ptr.value
        finally:
            if string_ptr:
                LocalFree(ctypes.cast(string_ptr, ctypes.c_void_p))
    finally:
        if descriptor:
            LocalFree(descriptor)


workspace = BASE / ("SddlApplyRollback_" + uuid.uuid4().hex)
project = workspace / "SddlProject"
project.mkdir(parents=True)

first = project / "first.txt"
second = project / "second.txt"

first_original = b"FIRST-ORIGINAL"
second_original = b"SECOND-ORIGINAL"

first.write_bytes(first_original)
second.write_bytes(second_original)

first_sddl_before = get_sddl(first)
second_sddl_before = get_sddl(second)

first_hash = module.RepairPatch._file_hash(first)
second_hash = module.RepairPatch._file_hash(second)

patch = {
    "version": 1,
    "project": project.name,
    "changes": [
        {
            "path": "first.txt",
            "action": "replace",
            "expected_sha256": first_hash,
            "content": "FIRST-REPLACED",
        },
        {
            "path": "second.txt",
            "action": "replace",
            "expected_sha256": second_hash,
            "content": "SECOND-REPLACED",
        },
    ],
}

repair = module.RepairPatch(workspace)
real_replace = os.replace
mid_sddl = {}
injected = []


def backup_callback(relative_path, target_path, original_bytes):
    pass


def injected_replace(source, destination):
    destination = Path(destination)

    if destination == second and not injected:
        injected.append(True)
        mid_sddl["first"] = get_sddl(first)
        raise PermissionError(13, "Injected second replacement failure")

    return real_replace(source, destination)


apply_error = None

print("=== APPLY + ROLLBACK SDDL TEST ===")
print("Workspace:", workspace)
print("Production module modified: NO")
print("Experimental module modified: NO")

try:
    os.replace = injected_replace
    try:
        repair.apply(project, patch, backup_callback)
    except module.PatchApplyError as exc:
        apply_error = exc
finally:
    os.replace = real_replace

if apply_error is None:
    raise AssertionError("Expected injected apply failure")

print("\nAPPLY ERROR:", apply_error)

if "rollback completed" not in str(apply_error).lower():
    raise AssertionError("Rollback was not reported as completed")

first_sddl_after = get_sddl(first)
second_sddl_after = get_sddl(second)

checks = {
    "FAILURE WAS INJECTED": len(injected) == 1,
    "FIRST FILE SDDL PRESERVED DURING REPLACEMENT":
        mid_sddl.get("first") == first_sddl_before,
    "FIRST FILE SDDL RESTORED AFTER ROLLBACK":
        first_sddl_after == first_sddl_before,
    "SECOND FILE SDDL UNCHANGED":
        second_sddl_after == second_sddl_before,
    "FIRST ORIGINAL CONTENT RESTORED":
        first.read_bytes() == first_original,
    "SECOND ORIGINAL CONTENT PRESERVED":
        second.read_bytes() == second_original,
    "FIRST ORIGINAL SHA256 RESTORED":
        module.RepairPatch._file_hash(first) == first_hash,
    "SECOND ORIGINAL SHA256 PRESERVED":
        module.RepairPatch._file_hash(second) == second_hash,
    "NO ATOMIC TEMP FILES LEFT":
        not list(project.glob(".black_repair_*.tmp")),
}

print("\n=== CHECK RESULTS ===")
for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")

print("\n=== SDDL DETAILS ===")
print("First original:", first_sddl_before)
print("First after replacement:", mid_sddl.get("first"))
print("First after rollback:", first_sddl_after)
print("Second original:", second_sddl_before)
print("Second after rollback:", second_sddl_after)

try:
    if not all(checks.values()):
        raise AssertionError("One or more SDDL integration checks failed")
    print("\nRESULT: PASS — APPLY AND ROLLBACK PRESERVED SDDL")
finally:
    shutil.rmtree(workspace)
