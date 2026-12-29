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
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.SetFilePointerEx.argtypes = [
    wintypes.HANDLE,
    ctypes.c_longlong,
    ctypes.POINTER(ctypes.c_longlong),
    wintypes.DWORD,
]
kernel32.SetFilePointerEx.restype = wintypes.BOOL

kernel32.SetEndOfFile.argtypes = [wintypes.HANDLE]
kernel32.SetEndOfFile.restype = wintypes.BOOL

kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
kernel32.FlushFileBuffers.restype = wintypes.BOOL


def handle_value(raw):
    value = int(raw) if isinstance(raw, int) else raw.value

    if value is None or value == INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error() or 1
        raise OSError(error, ctypes.FormatError(error))

    return value


def win_error(operation):
    error = ctypes.get_last_error() or 1
    raise OSError(error, f"{operation}: {ctypes.FormatError(error)}")


def seek_start(handle):
    if not kernel32.SetFilePointerEx(
        handle,
        0,
        None,
        FILE_BEGIN,
    ):
        win_error("SetFilePointerEx")


def read_all(handle):
    seek_start(handle)

    chunks = []
    buffer_size = 65536

    while True:
        buffer = ctypes.create_string_buffer(buffer_size)
        received = wintypes.DWORD(0)

        if not kernel32.ReadFile(
            handle,
            buffer,
            buffer_size,
            ctypes.byref(received),
            None,
        ):
            win_error("ReadFile")

        if received.value == 0:
            break

        chunks.append(buffer.raw[:received.value])

    return b"".join(chunks)


def write_replace(handle, data):
    seek_start(handle)

    if data:
        buffer = ctypes.create_string_buffer(data)
        total = 0

        while total < len(data):
            remaining = len(data) - total
            written = wintypes.DWORD(0)

            pointer = ctypes.cast(
                ctypes.byref(buffer, total),
                ctypes.c_void_p,
            )

            if not kernel32.WriteFile(
                handle,
                pointer,
                remaining,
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


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd, target_name = tempfile.mkstemp(
    prefix="_v21_owned_replace_target_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd)

target = Path(target_name)
replacement_source = target.with_name(
    target.stem + "_replacement.tmp"
)

handle = None
second_handle = None

original = b"V21 ORIGINAL CONTENT - RESTORE EXACTLY"
longer = (
    b"V21 LONGER PATCH CONTENT "
    b"WITH ADDITIONAL DATA TO TEST FILE EXTENSION"
)
shorter = b"V21 SHORT"

try:
    target.write_bytes(original)
    replacement_source.write_bytes(b"FOREIGN REPLACEMENT")

    print("=== 1. OPEN EXISTING FILE EXCLUSIVELY ===")

    raw = kernel32.CreateFileW(
        str(target),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    handle = handle_value(raw)
    print("PASS: exclusive handle opened")

    print("\n=== 2. BLOCK SECOND OPEN ===")

    ctypes.set_last_error(0)

    raw_second = kernel32.CreateFileW(
        str(target),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    second_value = (
        int(raw_second)
        if isinstance(raw_second, int)
        else raw_second.value
    )

    if (
        second_value is not None
        and second_value != INVALID_HANDLE_VALUE
    ):
        second_handle = second_value
        raise AssertionError(
            "Second exclusive open unexpectedly succeeded"
        )

    second_error = ctypes.get_last_error()
    assert second_error == 32, (
        f"Expected ERROR_SHARING_VIOLATION 32, got {second_error}"
    )

    print("PASS: second open blocked, Windows error 32")

    print("\n=== 3. BLOCK PATH REPLACEMENT ===")

    try:
        os.replace(replacement_source, target)
    except OSError as exc:
        print("Replacement blocked:", repr(exc))
    else:
        raise AssertionError(
            "os.replace unexpectedly replaced the locked target"
        )

    assert target.exists()
    assert replacement_source.exists()
    print("PASS: target path replacement blocked")

    print("\n=== 4. READ ORIGINAL THROUGH HANDLE ===")

    actual = read_all(handle)
    assert actual == original, (
        f"Original content mismatch: {actual!r}"
    )

    print("PASS: exact original bytes read through handle")

    print("\n=== 5. WRITE LONGER CONTENT ===")

    write_replace(handle, longer)
    actual = read_all(handle)

    assert actual == longer
    print("PASS: longer content written and verified")
    print("Length:", len(actual))

    print("\n=== 6. WRITE SHORTER CONTENT AND TRUNCATE ===")

    write_replace(handle, shorter)
    actual = read_all(handle)

    assert actual == shorter
    assert len(actual) == len(shorter)

    print("PASS: shorter content written")
    print("PASS: old trailing bytes removed")
    print("Length:", len(actual))

    print("\n=== 7. RESTORE ORIGINAL THROUGH SAME HANDLE ===")

    write_replace(handle, original)
    actual = read_all(handle)

    assert actual == original

    print("PASS: original content restored through retained handle")

    print("\n=== 8. VERIFY FLUSHED CONTENT AFTER CLOSE ===")

    if not kernel32.CloseHandle(handle):
        win_error("CloseHandle")

    handle = None

    disk_content = target.read_bytes()
    assert disk_content == original

    print("PASS: exact original content verified after close")

    print("\nRESULT: ALL 8 TEST STAGES PASSED")

finally:
    if second_handle is not None:
        kernel32.CloseHandle(second_handle)

    if handle is not None:
        if not kernel32.CloseHandle(handle):
            print(
                "WARNING: CloseHandle failed:",
                ctypes.get_last_error(),
            )

    for path in (replacement_source, target):
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            print("CLEANUP WARNING:", path, repr(exc))