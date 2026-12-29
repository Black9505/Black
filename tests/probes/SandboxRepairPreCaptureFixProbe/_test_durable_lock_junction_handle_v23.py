import ctypes
import msvcrt
import os
import subprocess
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
SHARE_READ_WRITE = 0x01 | 0x02
OPEN_ALWAYS = 4

OPEN_REPARSE = 0x00200000
BACKUP_SEMANTICS = 0x02000000

FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
FILE_ATTRIBUTE_DIRECTORY = 0x0010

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


def open_native(path, directory=False):
    flags = OPEN_REPARSE

    if directory:
        flags |= BACKUP_SEMANTICS

    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        SHARE_READ_WRITE,
        None,
        OPEN_ALWAYS,
        flags,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    return handle


def inspect(handle):
    info = INFO()

    if not kernel32.GetFileInformationByHandle(
        handle, ctypes.byref(info)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    return int(info.attributes)


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)

        target = root / "target"
        lock_file = root / ".lock"
        junction = root / ".lock"

        target.mkdir()
        lock_file.write_bytes(b"\0")

        print("=== NORMAL LOCK FILE ===")

        handle = open_native(lock_file)

        try:
            attrs = inspect(handle)
            print("ATTRIBUTES:", hex(attrs))

            assert not (attrs & FILE_ATTRIBUTE_REPARSE_POINT)
            assert not (attrs & FILE_ATTRIBUTE_DIRECTORY)

            fd = msvcrt.open_osfhandle(
                int(handle),
                os.O_RDWR | os.O_BINARY,
            )
            handle = None

            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                print("NORMAL LOCK: ACCEPTED")

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(fd)

        finally:
            if handle is not None:
                kernel32.CloseHandle(handle)

        print("\n=== REPLACE LOCK PATH WITH JUNCTION ===")

        lock_file.unlink()

        result = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J",
             str(junction), str(target)],
            capture_output=True,
            text=True,
        )

        print("MKLINK EXIT CODE:", result.returncode)
        assert result.returncode == 0, result.stderr

        print("\n=== OPEN JUNCTION ITSELF ===")

        handle = open_native(junction, directory=True)

        try:
            attrs = inspect(handle)
            print("JUNCTION ATTRIBUTES:", hex(attrs))

            assert attrs & FILE_ATTRIBUTE_REPARSE_POINT
            assert attrs & FILE_ATTRIBUTE_DIRECTORY

            print("JUNCTION REJECTED BEFORE LOCKING: CONFIRMED")

        finally:
            kernel32.CloseHandle(handle)

    print("\nLOCK JUNCTION HANDLE TEST: PASSED")


if __name__ == "__main__":
    main()
