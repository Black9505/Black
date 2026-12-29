import ctypes
import os
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
ERROR_SHARING_VIOLATION = 32

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def handle_value(handle):
    return int(handle) if isinstance(handle, int) else handle.value


def open_reader(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ,
        FILE_SHARE_READ,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    value = handle_value(handle)

    if value is None or value == ctypes.c_void_p(-1).value:
        code = ctypes.get_last_error()
        raise OSError(code, ctypes.FormatError(code))

    return value


def attempt_exclusive_writer(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    value = handle_value(handle)

    if value is None or value == ctypes.c_void_p(-1).value:
        return None, ctypes.get_last_error()

    return value, 0


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd, name = tempfile.mkstemp(
    prefix="_v21_open_conflict_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd)

target = Path(name)
reader = None
writer = None

original = b"ORIGINAL FILE CONTENT - MUST NOT CHANGE"

try:
    target.write_bytes(original)

    print("=== 1. OPEN FILE WITH READER HANDLE ===")
    reader = open_reader(target)
    print("PASS: reader handle opened")

    print("\n=== 2. ATTEMPT EXCLUSIVE WRITER OPEN ===")
    writer, error = attempt_exclusive_writer(target)

    if writer is not None:
        raise AssertionError(
            "Exclusive writer unexpectedly opened while reader was active"
        )

    print("Windows error code:", error)

    if error != ERROR_SHARING_VIOLATION:
        raise AssertionError(
            f"Expected sharing violation 32, got {error}"
        )

    print("PASS: exclusive writer rejected with ERROR_SHARING_VIOLATION")

    print("\n=== 3. VERIFY NO FALLBACK OR FILE MUTATION ===")
    actual = target.read_bytes()

    if actual != original:
        raise AssertionError("File content changed unexpectedly")

    print("PASS: original file content unchanged")
    print("PASS: exclusive-open failure did not trigger pathname write")

    print("\n=== 4. CLOSE READER HANDLE ===")
    if not kernel32.CloseHandle(reader):
        code = ctypes.get_last_error()
        raise OSError(code, ctypes.FormatError(code))

    reader = None
    print("PASS: reader handle closed")

    print("\nRESULT: EXCLUSIVE OPEN CONFLICT TEST PASSED")

finally:
    if writer is not None:
        if not kernel32.CloseHandle(writer):
            print("CLEANUP WARNING: writer CloseHandle failed")

    if reader is not None:
        if not kernel32.CloseHandle(reader):
            print("CLEANUP WARNING: reader CloseHandle failed")

    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        print("CLEANUP WARNING:", repr(exc))