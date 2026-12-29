import os
import uuid
import shutil
import ctypes
import subprocess
from ctypes import wintypes
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

BASE = Path(__file__).resolve().parent
spec = spec_from_file_location(
    "repair_patch_protected_sddl_test",
    BASE / "repair_patch_acl_lazy_v4_localfree_experimental.py",
)
module = module_from_spec(spec)
spec.loader.exec_module(module)

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
OWNER = 0x1
GROUP = 0x2
DACL = 0x4
SECURITY_INFO = OWNER | GROUP | DACL
SE_DACL_PROTECTED = 0x1000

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

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD),
]
GetSecurityDescriptorControl.restype = wintypes.BOOL

ConvertSecurityDescriptorToStringSecurityDescriptorW = (
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
)
ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(wintypes.DWORD),
]
ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL

LocalFree = kernel32.LocalFree
LocalFree.argtypes = [ctypes.c_void_p]
LocalFree.restype = ctypes.c_void_p


def security_snapshot(path):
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
        control = wintypes.WORD()
        revision = wintypes.DWORD()
        if not GetSecurityDescriptorControl(
            descriptor, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        ok = ConvertSecurityDescriptorToStringSecurityDescriptorW(
            descriptor, 1, SECURITY_INFO,
            ctypes.byref(string_ptr), ctypes.byref(string_length),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            return (
                string_ptr.value,
                bool(control.value & SE_DACL_PROTECTED),
            )
        finally:
            if string_ptr:
                LocalFree(ctypes.cast(string_ptr, ctypes.c_void_p))
    finally:
        if descriptor:
            LocalFree(descriptor)


workspace = BASE / ("ProtectedSddlApplyRollback_" + uuid.uuid4().hex)
project = workspace / "ProtectedProject"
project.mkdir(parents=True)

first = project / "first.txt"
second = project / "second.txt"

first_original = b"PROTECTED-FIRST-ORIGINAL"
second_original = b"INHERITED-SECOND-ORIGINAL"

first.write_bytes(first_original)
second.write_bytes(second_original)

# Disable inheritance on first file, preserving inherited ACEs as explicit ACEs.
result = subprocess.run(
    ["icacls.exe", str(first), "/inheritance:d"],
    capture_output=True,
    text=True,
)
if result.returncode != 0:
    raise RuntimeError(
        "icacls failed: " + result.stdout + "\n" + result.stderr
    )

first_sddl_before, first_protected_before = security_snapshot(first)
second_sddl_before, second_protected_before = security_snapshot(second)

if not first_protected_before:
    raise AssertionError("First file DACL is not protected")
if second_protected_before:
    raise AssertionError("Second file unexpectedly has protected DACL")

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
            "content": "PROTECTED-FIRST-REPLACED",
        },
        {
            "path": "second.txt",
            "action": "replace",
            "expected_sha256": second_hash,
            "content": "INHERITED-SECOND-REPLACED",
        },
    ],
}

repair = module.RepairPatch(workspace)
real_replace = os.replace
mid_snapshot = {}
injected = []


def backup_callback(relative_path, target_path, original_bytes):
    pass


def injected_replace(source, destination):
    destination = Path(destination)
    if destination == second and not injected:
        injected.append(True)
        mid_snapshot["first"] = security_snapshot(first)
        raise PermissionError(13, "Injected second replacement failure")
    return real_replace(source, destination)


print("=== PROTECTED DACL APPLY + ROLLBACK TEST ===")
print("Workspace:", workspace)
print("First DACL protected before:", first_protected_before)
print("Second DACL protected before:", second_protected_before)
print("Production module modified: NO")
print("Experimental module modified: NO")

apply_error = None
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
if "rollback completed" not in str(apply_error).lower():
    raise AssertionError("Rollback was not reported as completed")

first_sddl_after, first_protected_after = security_snapshot(first)
second_sddl_after, second_protected_after = security_snapshot(second)

mid_sddl, mid_protected = mid_snapshot["first"]

checks = {
    "SECOND REPLACEMENT FAILURE INJECTED": len(injected) == 1,
    "FIRST FILE WAS PROTECTED BEFORE APPLY": first_protected_before,
    "SECOND FILE WAS INHERITABLE BEFORE APPLY": not second_protected_before,
    "PROTECTED DACL PRESERVED AFTER REPLACEMENT":
        mid_sddl == first_sddl_before and mid_protected,
    "PROTECTED DACL PRESERVED AFTER ROLLBACK":
        first_sddl_after == first_sddl_before and first_protected_after,
    "INHERITED DACL PRESERVED AFTER ROLLBACK":
        second_sddl_after == second_sddl_before and not second_protected_after,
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

print("\n=== PROTECTED DACL SDDL ===")
print("Before:", first_sddl_before)
print("After replacement:", mid_sddl)
print("After rollback:", first_sddl_after)
print("Protected flag after replacement:", mid_protected)
print("Protected flag after rollback:", first_protected_after)

print("\n=== INHERITED DACL SDDL ===")
print("Before:", second_sddl_before)
print("After rollback:", second_sddl_after)

try:
    if not all(checks.values()):
        raise AssertionError("Protected DACL integration checks failed")
    print("\nRESULT: PASS — PROTECTED AND INHERITED DACL PRESERVED")
finally:
    shutil.rmtree(workspace)
