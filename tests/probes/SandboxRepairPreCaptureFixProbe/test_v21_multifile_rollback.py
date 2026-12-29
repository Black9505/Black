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
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.SetFilePointerEx.argtypes = [
    wintypes.HANDLE, ctypes.c_longlong,
    ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD,
]
kernel32.SetFilePointerEx.restype = wintypes.BOOL

kernel32.SetEndOfFile.argtypes = [wintypes.HANDLE]
kernel32.SetEndOfFile.restype = wintypes.BOOL

kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
kernel32.FlushFileBuffers.restype = wintypes.BOOL


def win_error(operation):
    error = ctypes.get_last_error() or 1
    raise OSError(error, f"{operation}: {ctypes.FormatError(error)}")


def get_handle(raw):
    value = int(raw) if isinstance(raw, int) else raw.value

    if value is None or value == INVALID_HANDLE_VALUE:
        win_error("CreateFileW")

    return value


def open_exclusive(path):
    raw = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    return get_handle(raw)


def seek_start(handle):
    if not kernel32.SetFilePointerEx(
        handle, 0, None, FILE_BEGIN
    ):
        win_error("SetFilePointerEx")


def read_all(handle):
    seek_start(handle)
    chunks = []

    while True:
        buffer = ctypes.create_string_buffer(65536)
        received = wintypes.DWORD(0)

        if not kernel32.ReadFile(
            handle, buffer, 65536,
            ctypes.byref(received), None
        ):
            win_error("ReadFile")

        if received.value == 0:
            break

        chunks.append(buffer.raw[:received.value])

    return b"".join(chunks)


def write_replace(handle, data):
    seek_start(handle)
    total = 0

    if data:
        buffer = ctypes.create_string_buffer(data)

        while total < len(data):
            written = wintypes.DWORD(0)
            pointer = ctypes.cast(
                ctypes.byref(buffer, total),
                ctypes.c_void_p,
            )

            if not kernel32.WriteFile(
                handle,
                pointer,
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

    if not kernel32.FlushFileBuffers(handle):
        win_error("FlushFileBuffers")


def partial_write(handle, data, count):
    seek_start(handle)

    part = data[:count]
    buffer = ctypes.create_string_buffer(part)
    written = wintypes.DWORD(0)

    if not kernel32.WriteFile(
        handle,
        buffer,
        len(part),
        ctypes.byref(written),
        None,
    ):
        win_error("partial WriteFile")

    if written.value != count:
        raise AssertionError(
            f"Expected {count} partial bytes, got {written.value}"
        )

    return written.value


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd1, name1 = tempfile.mkstemp(
    prefix="_v21_transaction_first_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd1)

fd2, name2 = tempfile.mkstemp(
    prefix="_v21_transaction_second_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd2)

first = Path(name1)
second = Path(name2)

handles = []

original_first = b"FIRST FILE ORIGINAL CONTENT"
original_second = b"SECOND FILE ORIGINAL CONTENT"

patch_first = b"FIRST FILE PATCHED CONTENT - NEW"
patch_second = b"SECOND FILE PATCHED CONTENT - NEW"

transaction_failed = False
rollback_errors = []

try:
    first.write_bytes(original_first)
    second.write_bytes(original_second)

    print("=== 1. OPEN BOTH FILES EXCLUSIVELY ===")

    h1 = open_exclusive(first)
    handles.append(h1)

    h2 = open_exclusive(second)
    handles.append(h2)

    assert read_all(h1) == original_first
    assert read_all(h2) == original_second

    print("PASS: first file opened and verified")
    print("PASS: second file opened and verified")

    print("\n=== 2. APPLY FIRST FILE PATCH ===")

    write_replace(h1, patch_first)
    assert read_all(h1) == patch_first

    print("PASS: first file patched through retained handle")

    print("\n=== 3. INJECT FAILURE DURING SECOND FILE PATCH ===")

    partial_count = 12
    written = partial_write(h2, patch_second, partial_count)

    assert written == partial_count
    assert read_all(h2) != original_second

    print("PASS: second file partially modified")
    print("Partial bytes written:", written)

    try:
        raise RuntimeError(
            "INJECTED TRANSACTION FAILURE ON SECOND FILE"
        )
    except RuntimeError as exc:
        transaction_failed = True
        print("PASS: transaction failure caught:", str(exc))

    assert transaction_failed

    print("\n=== 4. ROLLBACK SECOND FILE ===")

    try:
        write_replace(h2, original_second)
        assert read_all(h2) == original_second
        print("PASS: second file restored")
    except Exception as exc:
        rollback_errors.append(("second", repr(exc)))
        print("FAIL: second file rollback:", repr(exc))

    print("\n=== 5. ROLLBACK FIRST FILE ===")

    try:
        write_replace(h1, original_first)
        assert read_all(h1) == original_first
        print("PASS: first file restored")
    except Exception as exc:
        rollback_errors.append(("first", repr(exc)))
        print("FAIL: first file rollback:", repr(exc))

    print("\n=== 6. CLOSE BOTH HANDLES ===")

    for handle in reversed(handles):
        if not kernel32.CloseHandle(handle):
            win_error("CloseHandle")

    handles.clear()

    print("PASS: both handles closed")

    print("\n=== 7. VERIFY BOTH FILES ON DISK ===")

    disk_first = first.read_bytes()
    disk_second = second.read_bytes()

    first_ok = disk_first == original_first
    second_ok = disk_second == original_second

    print("First file restored:", first_ok)
    print("Second file restored:", second_ok)

    assert first_ok, "First file does not match original"
    assert second_ok, "Second file does not match original"
    assert not rollback_errors, rollback_errors

    print("\nRESULT: MULTIFILE ROLLBACK PASSED")

finally:
    for handle in reversed(handles):
        if not kernel32.CloseHandle(handle):
            print(
                "CLEANUP WARNING: CloseHandle failed:",
                ctypes.get_last_error(),
            )

    for path in (first, second):
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            print("CLEANUP WARNING:", path, repr(exc))