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


def write_all(handle, data):
    if not kernel32.SetFilePointerEx(
        handle, 0, None, FILE_BEGIN
    ):
        win_error("SetFilePointerEx")

    total = 0

    while total < len(data):
        buffer = ctypes.create_string_buffer(data[total:])
        written = wintypes.DWORD(0)

        if not kernel32.WriteFile(
            handle,
            buffer,
            len(data) - total,
            ctypes.byref(written),
            None,
        ):
            win_error("WriteFile")

        if written.value == 0:
            raise OSError("WriteFile returned zero bytes")

        total += written.value

    if not kernel32.SetEndOfFile(handle):
        win_error("SetEndOfFile")


def flush_real(handle):
    if not kernel32.FlushFileBuffers(handle):
        win_error("FlushFileBuffers")


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd, name = tempfile.mkstemp(
    prefix="_v21_flush_recovery_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd)

target = Path(name)
handle = None

original = b"ORIGINAL CONTENT - MUST SURVIVE FLUSH FAILURE"
patch = b"PATCH CONTENT - FLUSH WILL FAIL ONCE"

try:
    target.write_bytes(original)

    print("=== 1. OPEN EXCLUSIVE HANDLE ===")
    handle = open_exclusive(target)
    print("PASS: exclusive handle opened")

    print("\n=== 2. WRITE PATCH ===")
    write_all(handle, patch)
    print("PASS: patch bytes written")
    print("PASS: file length adjusted")

    print("\n=== 3. INJECT ONE FLUSH FAILURE ===")
    flush_calls = 0

    def flush_with_one_failure():
        global flush_calls
        flush_calls += 1

        if flush_calls == 1:
            ctypes.set_last_error(29)
            return False

        flush_real(handle)
        return True

    try:
        if not flush_with_one_failure():
            win_error("Injected FlushFileBuffers")
        raise AssertionError("Injected flush failure was not detected")
    except OSError as exc:
        print("PASS: injected flush failure detected:", repr(exc))

    if flush_calls != 1:
        raise AssertionError(f"Unexpected flush call count: {flush_calls}")

    print("\n=== 4. RESTORE ORIGINAL THROUGH SAME HANDLE ===")
    write_all(handle, original)
    flush_real(handle)

    print("PASS: original bytes rewritten through retained handle")
    print("PASS: restoration flush completed")

    print("\n=== 5. CLOSE HANDLE ===")
    if not kernel32.CloseHandle(handle):
        win_error("CloseHandle")
    handle = None
    print("PASS: handle closed")

    print("\n=== 6. VERIFY FINAL FILE CONTENT ===")
    actual = target.read_bytes()

    if actual != original:
        raise AssertionError("Original content was not restored")

    print("PASS: exact original bytes verified after close")
    print("\nRESULT: FLUSH FAILURE RECOVERY PROBE PASSED")

finally:
    if handle is not None:
        if not kernel32.CloseHandle(handle):
            print("CLEANUP WARNING: CloseHandle failed")

    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        print("CLEANUP WARNING:", repr(exc))