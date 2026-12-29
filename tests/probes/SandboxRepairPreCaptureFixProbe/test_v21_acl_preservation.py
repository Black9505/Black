import ctypes
import sys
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


def fail(operation):
    code = ctypes.get_last_error() or 1
    raise OSError(code, f"{operation}: {ctypes.FormatError(code)}")


def main():
    path = Path(sys.argv[1])
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        0,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    invalid = ctypes.c_void_p(-1).value
    value = int(handle) if isinstance(handle, int) else handle.value

    if value is None or value == invalid:
        fail("CreateFileW")

    try:
        data = b"V21 ACL PRESERVATION TEST - UPDATED CONTENT"
        if not kernel32.SetFilePointerEx(handle, 0, None, FILE_BEGIN):
            fail("SetFilePointerEx")

        buffer = ctypes.create_string_buffer(data)
        written = wintypes.DWORD(0)

        if not kernel32.WriteFile(
            handle, buffer, len(data),
            ctypes.byref(written), None
        ):
            fail("WriteFile")

        if written.value != len(data):
            raise AssertionError(
                f"Short write: {written.value}/{len(data)}"
            )

        if not kernel32.SetEndOfFile(handle):
            fail("SetEndOfFile")

        if not kernel32.FlushFileBuffers(handle):
            fail("FlushFileBuffers")

        print("PASS: exclusive handle opened")
        print("PASS: content written in-place")
        print("PASS: file truncated to new length")
        print("PASS: FlushFileBuffers completed")
    finally:
        if not kernel32.CloseHandle(handle):
            fail("CloseHandle")

    if path.read_bytes() != data:
        raise AssertionError("Final file content mismatch")

    print("PASS: final content verified after handle close")


if __name__ == "__main__":
    main()