import os
import sys
import ctypes
import tempfile
from ctypes import wintypes
from pathlib import Path

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
OWNER_SECURITY_INFORMATION = 0x00000001
GROUP_SECURITY_INFORMATION = 0x00000002
DACL_SECURITY_INFORMATION = 0x00000004
PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
UNPROTECTED_DACL_SECURITY_INFORMATION = 0x20000000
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

SetNamedSecurityInfoW = advapi.SetNamedSecurityInfoW
SetNamedSecurityInfoW.argtypes = [
    wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p,
]
SetNamedSecurityInfoW.restype = wintypes.DWORD

GetSecurityDescriptorControl = advapi.GetSecurityDescriptorControl
GetSecurityDescriptorControl.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.WORD),
    ctypes.POINTER(wintypes.DWORD),
]
GetSecurityDescriptorControl.restype = wintypes.BOOL

LocalFree = kernel32.LocalFree
LocalFree.argtypes = [ctypes.c_void_p]
LocalFree.restype = ctypes.c_void_p


def copy_owner_group_dacl(source, destination):
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()

    result = GetNamedSecurityInfoW(
        str(source), SE_FILE_OBJECT,
        OWNER_SECURITY_INFORMATION |
        GROUP_SECURITY_INFORMATION |
        DACL_SECURITY_INFORMATION,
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

        flags = (
            OWNER_SECURITY_INFORMATION |
            GROUP_SECURITY_INFORMATION |
            DACL_SECURITY_INFORMATION
        )

        if control.value & SE_DACL_PROTECTED:
            flags |= PROTECTED_DACL_SECURITY_INFORMATION
        else:
            flags |= UNPROTECTED_DACL_SECURITY_INFORMATION

        result = SetNamedSecurityInfoW(
            str(destination), SE_FILE_OBJECT, flags,
            owner, group, dacl, None
        )

        if result != 0:
            raise OSError(result, "SetNamedSecurityInfoW failed")

        print("SECURITY API COPY: SUCCESS")
        print(f"Source descriptor control: 0x{control.value:04X}")
        print(f"DACL protected: {bool(control.value & SE_DACL_PROTECTED)}")

    finally:
        if descriptor:
            LocalFree(descriptor)


def run_case(label, target):
    target = Path(target)
    temporary = None

    print(f"\n=== {label} ===")
    print(f"Target: {target}")

    fd, name = tempfile.mkstemp(
        prefix=".named_security_",
        suffix=".tmp",
        dir=str(target.parent),
    )
    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(b"NAMED SECURITY API REPLACEMENT")
            stream.flush()
            os.fsync(stream.fileno())

        copy_owner_group_dacl(target, temporary)

        identity_before = os.stat(temporary)
        identity_before = (identity_before.st_dev, identity_before.st_ino)

        os.replace(temporary, target)
        temporary = None

        identity_after = os.stat(target)
        identity_after = (identity_after.st_dev, identity_after.st_ino)

        print("Identity before:", identity_before)
        print("Identity after: ", identity_after)
        print("Identity preserved:", identity_before == identity_after)
        print("Content:", target.read_bytes().decode("ascii"))
        print("RESULT:", "PASS" if identity_before == identity_after else "FAIL")

    finally:
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    if os.name != "nt":
        raise RuntimeError("Windows only")

    root = Path(sys.argv[1])

    run_case(
        "INHERITED DACL",
        root / "AclBaselineProbe" / "baseline.txt",
    )

    run_case(
        "PROTECTED DACL",
        root / "ProtectedDaclProbe" / "protected-target.txt",
    )
