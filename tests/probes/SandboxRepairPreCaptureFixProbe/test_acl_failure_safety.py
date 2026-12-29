import os
import ctypes
import tempfile
import hashlib
from pathlib import Path
from ctypes import wintypes

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SE_FILE_OBJECT = 1
OWNER = 0x1
GROUP = 0x2
DACL = 0x4
PROTECTED = 0x80000000
UNPROTECTED = 0x20000000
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


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_security(source, destination, fail_stage):
    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()

    if fail_stage == "get":
        raise OSError(5, "INJECTED GetNamedSecurityInfoW failure")

    result = GetNamedSecurityInfoW(
        str(source), SE_FILE_OBJECT, OWNER | GROUP | DACL,
        ctypes.byref(owner), ctypes.byref(group),
        ctypes.byref(dacl), ctypes.byref(sacl),
        ctypes.byref(descriptor),
    )

    if result:
        raise OSError(result, "GetNamedSecurityInfoW failed")

    try:
        control = wintypes.WORD()
        revision = wintypes.DWORD()

        if not GetSecurityDescriptorControl(
            descriptor, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        if fail_stage == "set":
            raise OSError(5, "INJECTED SetNamedSecurityInfoW failure")

        flags = OWNER | GROUP | DACL
        flags |= (
            PROTECTED
            if control.value & SE_DACL_PROTECTED
            else UNPROTECTED
        )

        result = SetNamedSecurityInfoW(
            str(destination), SE_FILE_OBJECT, flags,
            owner, group, dacl, None
        )

        if result:
            raise OSError(result, "SetNamedSecurityInfoW failed")

    finally:
        if descriptor:
            LocalFree(descriptor)


def run_case(root, stage):
    folder = root / "AclFailureInjectionProbe"
    folder.mkdir(exist_ok=True)

    target = folder / f"target_{stage}.txt"
    target.write_bytes(f"ORIGINAL-{stage}".encode("ascii"))

    original_hash = sha256(target)
    original_content = target.read_bytes()
    replace_called = False
    temporary = None

    print(f"\n=== INJECTED {stage.upper()} FAILURE ===")
    print("Original SHA256:", original_hash)

    fd, name = tempfile.mkstemp(
        prefix=".acl_failure_",
        suffix=".tmp",
        dir=str(folder),
    )
    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(b"REPLACEMENT-CONTENT")
            stream.flush()
            os.fsync(stream.fileno())

        # ACL must be copied successfully before replacement is allowed.
        copy_security(target, temporary, stage)

        replace_called = True
        os.replace(temporary, target)
        temporary = None

    except OSError as exc:
        print("EXPECTED ERROR:", str(exc))

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    final_hash = sha256(target)
    final_content = target.read_bytes()
    leftovers = list(folder.glob(".acl_failure_*.tmp"))

    checks = {
        "ORIGINAL CONTENT PRESERVED": final_content == original_content,
        "ORIGINAL HASH PRESERVED": final_hash == original_hash,
        "REPLACE NOT CALLED": not replace_called,
        "TEMP FILE CLEANED": len(leftovers) == 0,
    }

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    print("Final content:", final_content.decode("ascii"))
    print("Temporary files remaining:", len(leftovers))

    if not all(checks.values()):
        raise AssertionError(f"Safety test failed at stage: {stage}")

    print("RESULT: PASS")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent

    run_case(root, "get")
    run_case(root, "set")

    print("\nALL ACL FAILURE SAFETY TESTS PASSED")
