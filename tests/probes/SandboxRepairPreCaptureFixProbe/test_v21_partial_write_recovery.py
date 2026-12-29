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


root = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

fd, name = tempfile.mkstemp(
    prefix="_v21_partial_recovery_",
    suffix=".tmp",
    dir=str(root),
)
os.close(fd)

target = Path(name)
handle = None

original = (
    b"ORIGINAL CONTENT: "
    b"THIS MUST BE RESTORED EXACTLY AFTER PARTIAL FAILURE"
)

patch = (
    b"NEW PATCH CONTENT: "
    b"THIS WRITE WILL BE INTERRUPTED INTENTIONALLY"
)

try:
    target.write_bytes(original)

    print("=== 1. OPEN EXCLUSIVE HANDLE ===")

    raw = kernel32.CreateFileW(
        str(target),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    handle = get_handle(raw)
    assert read_all(handle) == original

    print("PASS: exclusive handle opened")
    print("PASS: original content verified")

    print("\n=== 2. INJECT PARTIAL WRITE FAILURE ===")

    seek_start(handle)

    partial_size = 11
    partial = patch[:partial_size]
    buffer = ctypes.create_string_buffer(partial)
    written = wintypes.DWORD(0)

    if not kernel32.WriteFile(
        handle,
        buffer,
        len(partial),
        ctypes.byref(written),
        None,
    ):
        win_error("Injected partial WriteFile")

    assert written.value == partial_size

    print("PASS: partial bytes written:", written.value)

    try:
        raise RuntimeError(
            "INJECTED FAILURE after partial WriteFile"
        )
    except RuntimeError as exc:
        print("PASS: injected failure caught:", str(exc))

    damaged = read_all(handle)

    assert damaged != original
    assert damaged.startswith(partial)

    print("PASS: test confirmed file was partially modified")
    print("Intermediate length:", len(damaged))

    print("\n=== 3. RESTORE ORIGINAL THROUGH SAME HANDLE ===")

    write_replace(handle, original)

    restored = read_all(handle)
    assert restored == original

    print("PASS: original restored through retained handle")
    print("PASS: exact byte comparison succeeded")

    print("\n=== 4. VERIFY AFTER FLUSH AND CLOSE ===")

    if not kernel32.CloseHandle(handle):
        win_error("CloseHandle")

    handle = None

    disk_data = target.read_bytes()
    assert disk_data == original

    print("PASS: disk content exactly matches original")
    print("\nRESULT: PARTIAL WRITE RECOVERY PASSED")

finally:
    if handle is not None:
        if not kernel32.CloseHandle(handle):
            print("WARNING: CloseHandle failed:", ctypes.get_last_error())

    try:
        if target.exists():
            target.unlink()
    except OSError as exc:
        print("CLEANUP WARNING:", repr(exc))