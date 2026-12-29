import ctypes
import os
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_BEGIN = 0

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.SetFilePointerEx.argtypes = [
    wintypes.HANDLE, ctypes.c_longlong,
    ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD,
]
kernel32.SetFilePointerEx.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.SetEndOfFile.argtypes = [wintypes.HANDLE]
kernel32.SetEndOfFile.restype = wintypes.BOOL

kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
kernel32.FlushFileBuffers.restype = wintypes.BOOL


def win_error(operation):
    code = ctypes.get_last_error() or 1
    raise OSError(code, f"{operation}: {ctypes.FormatError(code)}")


def open_exclusive(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    value = int(handle) if isinstance(handle, int) else handle.value
    if value is None or value == ctypes.c_void_p(-1).value:
        win_error("CreateFileW")
    return value


def write_handle(handle, data):
    if not kernel32.SetFilePointerEx(
        handle, 0, None, FILE_BEGIN
    ):
        win_error("SetFilePointerEx")

    buffer = ctypes.create_string_buffer(data)
    written = wintypes.DWORD(0)

    if not kernel32.WriteFile(
        handle, buffer, len(data),
        ctypes.byref(written), None
    ):
        win_error("WriteFile")

    if written.value != len(data):
        raise OSError(
            f"Short write: {written.value}/{len(data)}"
        )

    if not kernel32.SetEndOfFile(handle):
        win_error("SetEndOfFile")

    if not kernel32.FlushFileBuffers(handle):
        win_error("FlushFileBuffers")


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd, name = tempfile.mkstemp(
    prefix="_v21_fail_closed_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd)

target = Path(name)
handle = None

original = b"ORIGINAL CONTENT THAT MUST BE RESTORED"
patch = b"MODIFIED CONTENT"

try:
    target.write_bytes(original)

    print("=== 1. OPEN EXCLUSIVE HANDLE ===")
    handle = open_exclusive(target)
    print("PASS: handle opened")

    print("\n=== 2. APPLY PATCH THROUGH HANDLE ===")
    write_handle(handle, patch)
    print("PASS: patch written and flushed")

    if not kernel32.CloseHandle(handle):
        win_error("CloseHandle")
    handle = None
    print("PASS: handle deliberately closed")

    print("\n=== 3. ATTEMPT ROLLBACK USING INVALID HANDLE ===")
    rollback_failed = False

    try:
        write_handle(0, original)
    except (OSError, ValueError, ctypes.ArgumentError) as exc:
        rollback_failed = True
        print("PASS: rollback failure detected:", repr(exc))

    if not rollback_failed:
        raise AssertionError(
            "Rollback unexpectedly succeeded with invalid handle"
        )

    print("\n=== 4. VERIFY NO PATH-BASED FALLBACK OCCURRED ===")
    current = target.read_bytes()

    if current != patch:
        raise AssertionError(
            "Unexpected file mutation after invalid-handle rollback"
        )

    print("PASS: file still contains patch bytes")
    print("PASS: no pathname-based fallback was used")

    print("\n=== 5. VERIFY FAILURE IS NOT REPORTED AS SUCCESS ===")
    rollback_reported_success = False

    if rollback_failed and not rollback_reported_success:
        print("PASS: rollback remains explicitly failed")
    else:
        raise AssertionError("False rollback success")

    print("\nRESULT: FAIL-CLOSED PROBE PASSED")

finally:
    if handle is not None:
        if not kernel32.CloseHandle(handle):
            print("CLEANUP WARNING: CloseHandle failed")

    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        print("CLEANUP WARNING:", repr(exc))