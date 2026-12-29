import ctypes
import os
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
SHARE_ALL = 0x01 | 0x02 | 0x04
OPEN_EXISTING = 3
OPEN_REPARSE = 0x00200000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("low", wintypes.DWORD),
        ("high", wintypes.DWORD),
    ]


class INFO(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("creation", FILETIME),
        ("access", FILETIME),
        ("write", FILETIME),
        ("volume", wintypes.DWORD),
        ("size_high", wintypes.DWORD),
        ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD),
        ("index_high", wintypes.DWORD),
        ("index_low", wintypes.DWORD),
    ]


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

kernel32.GetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(INFO),
]
kernel32.GetFileInformationByHandle.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def open_path(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        SHARE_ALL,
        None,
        OPEN_EXISTING,
        OPEN_REPARSE,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def identity(handle):
    info = INFO()
    if not kernel32.GetFileInformationByHandle(
        handle, ctypes.byref(info)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    return (
        int(info.volume),
        (int(info.index_high) << 32) | int(info.index_low),
    )


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        lock = root / ".toctou.lock"
        moved = root / ".original.lock"

        lock.write_bytes(b"ORIGINAL_LOCK")

        print("=== OPEN ORIGINAL WITH DELETE SHARING ===")
        original_handle = open_path(lock)

        try:
            original_id = identity(original_handle)
            print("OPEN HANDLE ID:", original_id)

            print("\n=== REPLACE PATH TARGET ===")
            os.replace(lock, moved)
            lock.write_bytes(b"REPLACEMENT_LOCK")

            replacement_handle = open_path(lock)
            try:
                replacement_id = identity(replacement_handle)
                print("REPLACEMENT PATH ID:", replacement_id)

                matches = original_id == replacement_id
                print("IDENTITIES MATCH:", matches)

                assert not matches, (
                    "Replacement was not detected"
                )

                print("TOCTOU REPLACEMENT DETECTION: PASSED")
            finally:
                kernel32.CloseHandle(replacement_handle)

        finally:
            kernel32.CloseHandle(original_handle)

        print("\nORIGINAL CONTENT:", moved.read_bytes())
        print("REPLACEMENT CONTENT:", lock.read_bytes())

        assert moved.read_bytes() == b"ORIGINAL_LOCK"
        assert lock.read_bytes() == b"REPLACEMENT_LOCK"

    print("\nTOCTOU PROBE: PASSED")


if __name__ == "__main__":
    main()
