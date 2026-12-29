import ctypes
from ctypes import wintypes
from pathlib import Path

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
SACL_SECURITY_INFORMATION = 0x8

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

LocalFree = kernel32.LocalFree
LocalFree.argtypes = [ctypes.c_void_p]
LocalFree.restype = ctypes.c_void_p


def inspect_sacl(path):
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()

    result = GetNamedSecurityInfoW(
        str(path),
        SE_FILE_OBJECT,
        SACL_SECURITY_INFORMATION,
        ctypes.byref(owner),
        ctypes.byref(group),
        ctypes.byref(dacl),
        ctypes.byref(sacl),
        ctypes.byref(descriptor),
    )

    print(f"\nFILE: {path}")
    print("Win32 result:", result)

    if result == 0:
        try:
            print("SACL pointer present:", bool(sacl.value))
            print("RESULT: READ SUCCESS")
        finally:
            if descriptor:
                LocalFree(descriptor)
    else:
        print("RESULT: READ FAILED")
        print("Windows error:", ctypes.FormatError(result).strip())


root = Path(__file__).resolve().parent

inspect_sacl(root / "AclBaselineProbe" / "baseline.txt")
inspect_sacl(root / "ProtectedDaclProbe" / "protected-target.txt")
