import os
import sys
import uuid
import ctypes
import hashlib
import shutil
from ctypes import wintypes
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

BASE = Path(__file__).resolve().parent
MODULE_PATH = BASE / "repair_patch_acl_lazy_v10_experimental.py"

spec = spec_from_file_location("repair_patch_v6_acl_probe", MODULE_PATH)
mod = module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
SECURITY_INFO = 0x1 | 0x2 | 0x4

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


def sha(data):
    return hashlib.sha256(data).hexdigest()


workspace = BASE / ("V6_KBI_ACL_" + uuid.uuid4().hex)
project = workspace / "project"
project.mkdir(parents=True)

try:
    first = project / "first.txt"
    second = project / "second.txt"

    original_first = b"ORIGINAL-FIRST"
    original_second = b"ORIGINAL-SECOND"

    first.write_bytes(original_first)
    second.write_bytes(original_second)

    first_sddl_before = get_sddl(first)
    second_sddl_before = get_sddl(second)

    patch = {
        "version": 1,
        "project": project.name,
        "changes": [
            {
                "path": "first.txt",
                "action": "replace",
                "expected_sha256": sha(original_first),
                "content": "REPLACED-FIRST",
            },
            {
                "path": "second.txt",
                "action": "replace",
                "expected_sha256": sha(original_second),
                "content": "REPLACED-SECOND",
            },
        ],
    }

    RepairPatch = mod.RepairPatch
    engine = RepairPatch(workspace)

    original_atomic_replace = RepairPatch._atomic_replace
    calls = {"count": 0}

    def injected_atomic_replace(target, data):
        calls["count"] += 1
        if calls["count"] == 2:
            raise KeyboardInterrupt("INJECTED_BEFORE_SECOND_REPLACE")
        return original_atomic_replace(target, data)

    RepairPatch._atomic_replace = staticmethod(injected_atomic_replace)

    backups = []
    caught = None

    try:
        engine.apply(
            project,
            patch,
            lambda relative, target, original:
                backups.append((relative, original)),
        )
    except KeyboardInterrupt as exc:
        caught = exc
    finally:
        RepairPatch._atomic_replace = staticmethod(original_atomic_replace)

    assert caught is not None, "KeyboardInterrupt was not propagated"
    assert str(caught) == "INJECTED_BEFORE_SECOND_REPLACE"
    print("PASS: KeyboardInterrupt propagated")

    assert calls["count"] >= 2, calls
    print("PASS: interruption injected on second atomic replacement")

    assert first.read_bytes() == original_first
    assert second.read_bytes() == original_second
    print("PASS: both original file contents restored")

    first_sddl_after = get_sddl(first)
    second_sddl_after = get_sddl(second)

    assert first_sddl_after == first_sddl_before, (
        "First file SDDL mismatch after rollback"
    )
    print("PASS: first file Owner/Group/DACL SDDL restored")

    assert second_sddl_after == second_sddl_before, (
        "Second file SDDL mismatch after rollback"
    )
    print("PASS: second file Owner/Group/DACL SDDL unchanged")

    assert len(backups) == 2, backups
    print("PASS: backups completed before writes")

    leftovers = list(project.rglob(".black_repair_*.tmp"))
    assert not leftovers, leftovers
    print("PASS: no atomic temporary files remain")

    print("RESULT: PASS — KEYBOARDINTERRUPT ROLLBACK + ACL SDDL")

finally:
    shutil.rmtree(workspace, ignore_errors=True)
