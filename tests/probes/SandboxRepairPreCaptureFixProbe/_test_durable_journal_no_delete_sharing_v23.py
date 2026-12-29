import ctypes
import os
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
SHARE_READ_WRITE = 0x01 | 0x02
OPEN_EXISTING = 3
OPEN_REPARSE = 0x00200000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def open_without_delete_sharing(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        SHARE_READ_WRITE,
        None,
        OPEN_EXISTING,
        OPEN_REPARSE,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        lock = root / ".sharing.lock"
        moved = root / ".sharing.moved"

        lock.write_bytes(b"ORIGINAL")

        print("=== OPEN WITHOUT FILE_SHARE_DELETE ===")
        handle = open_without_delete_sharing(lock)

        try:
            print("HANDLE OPENED")

            print("\n=== ATTEMPT RENAME WHILE HANDLE IS OPEN ===")
            try:
                os.replace(lock, moved)
            except PermissionError as exc:
                print("RENAME BLOCKED:", repr(exc))
                assert getattr(exc, "winerror", None) == 32, (
                    f"Expected WinError 32, got {exc!r}"
                )
                print("SHARING VIOLATION CONFIRMED")
            else:
                raise AssertionError(
                    "Rename unexpectedly succeeded while handle was open"
                )

            assert lock.exists()
            assert not moved.exists()
            assert lock.read_bytes() == b"ORIGINAL"

        finally:
            if not kernel32.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())

        print("\n=== RETRY RENAME AFTER HANDLE CLOSE ===")
        os.replace(lock, moved)

        assert moved.read_bytes() == b"ORIGINAL"
        assert not lock.exists()

        print("RENAME AFTER CLOSE: PASSED")

    print("\nNO-DELETE-SHARING TEST: PASSED")


if __name__ == "__main__":
    main()
