import ctypes
import hashlib
import importlib.util
import os
from pathlib import Path
from ctypes import wintypes

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM\tests\AtomicRollbackControl_Test")
MODULE_PATH = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v7_experimental.py")
TARGET = ROOT / "original_target.bin"

TARGET.write_bytes(b"ORIGINAL_CONTENT_BEFORE_REPLACE_2026")

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GetNamedSecurityInfoW = advapi.GetNamedSecurityInfoW
GetNamedSecurityInfoW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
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
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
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
    sd = ctypes.c_void_p()
    text = wintypes.LPWSTR()

    result = GetNamedSecurityInfoW(
        str(path), 1, 0x7,
        ctypes.byref(owner), ctypes.byref(group),
        ctypes.byref(dacl), None, ctypes.byref(sd)
    )
    if result:
        raise OSError(result, "GetNamedSecurityInfoW failed")

    try:
        if not ConvertSecurityDescriptorToStringSecurityDescriptorW(
            sd, 1, 0x7, ctypes.byref(text), None
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return text.value
    finally:
        if text:
            LocalFree(ctypes.cast(text, ctypes.c_void_p))
        LocalFree(sd)

def sha256(data):
    return hashlib.sha256(data).hexdigest()

# Загружаем именно экспериментальный V7.
spec = importlib.util.spec_from_file_location("repair_v7_rollback_test", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

before_data = TARGET.read_bytes()
before_hash = sha256(before_data)
before_identity = module.RepairPatch._file_identity(TARGET)
before_sddl = get_sddl(TARGET)
before_temp = set(ROOT.glob(".black_repair_*.tmp"))

print("=== BEFORE ===")
print("CONTENT SHA256:", before_hash)
print("FILE IDENTITY:", before_identity)
print("ACL SDDL:", before_sddl)

original_replace = module.os.replace
injected = {"called": False}

def forced_replace_failure(src, dst):
    injected["called"] = True
    raise OSError("TEST_INJECTED_REPLACE_FAILURE")

caught = None

try:
    module.os.replace = forced_replace_failure

    try:
        module.RepairPatch._atomic_replace(
            TARGET,
            b"NEW_CONTENT_MUST_NOT_COMMIT"
        )
    except BaseException as exc:
        caught = exc
finally:
    module.os.replace = original_replace

after_data = TARGET.read_bytes()
after_hash = sha256(after_data)
after_identity = module.RepairPatch._file_identity(TARGET)
after_sddl = get_sddl(TARGET)
after_temp = set(ROOT.glob(".black_repair_*.tmp"))

print("\n=== FAILURE INJECTION ===")
print("REPLACE CALLED:", injected["called"])
print("EXCEPTION TYPE:", type(caught).__name__ if caught else None)
print("EXCEPTION:", repr(caught))

print("\n=== AFTER ===")
print("CONTENT SHA256:", after_hash)
print("FILE IDENTITY:", after_identity)
print("ACL SDDL:", after_sddl)

print("\n=== VERIFICATION ===")
print("ORIGINAL CONTENT PRESERVED:", after_data == before_data)
print("CONTENT HASH MATCH:", after_hash == before_hash)
print("FILE IDENTITY MATCH:", after_identity == before_identity)
print("ACL SDDL EXACT MATCH:", after_sddl == before_sddl)
print("TEMP FILES BEFORE:", len(before_temp))
print("TEMP FILES AFTER:", len(after_temp))
print("NO NEW TEMP FILES:", after_temp == before_temp)
print("EXPECTED INJECTED ERROR:",
      isinstance(caught, OSError)
      and "TEST_INJECTED_REPLACE_FAILURE" in str(caught))

passed = (
    injected["called"]
    and isinstance(caught, OSError)
    and "TEST_INJECTED_REPLACE_FAILURE" in str(caught)
    and after_data == before_data
    and after_hash == before_hash
    and after_identity == before_identity
    and after_sddl == before_sddl
    and after_temp == before_temp
)

print("\n=== FINAL RESULT ===")
print("PRE-COMMIT ROLLBACK SAFETY:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
