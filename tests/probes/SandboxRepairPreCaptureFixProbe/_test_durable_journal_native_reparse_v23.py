import ctypes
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
OPEN_EXISTING = 3

FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("low", wintypes.DWORD),
        ("high", wintypes.DWORD),
    ]


class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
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
    ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
]
kernel32.GetFileInformationByHandle.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def open_native(path, directory=False):
    flags = FILE_FLAG_OPEN_REPARSE_POINT

    if directory:
        flags |= FILE_FLAG_BACKUP_SEMANTICS

    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        SHARE_READ_WRITE,
        None,
        OPEN_EXISTING,
        flags,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    return handle


def get_info(handle):
    info = BY_HANDLE_FILE_INFORMATION()

    if not kernel32.GetFileInformationByHandle(
        handle, ctypes.byref(info)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    identity = (
        int(info.volume),
        (int(info.index_high) << 32) | int(info.index_low),
    )

    return int(info.attributes), identity


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)

        target = root / "target"
        junction = root / "junction"
        lock_file = root / ".native.lock"

        target.mkdir()
        lock_file.write_bytes(b"\0")

        print("=== CREATE JUNCTION ===")

        result = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J",
             str(junction), str(target)],
            capture_output=True,
            text=True,
        )

        print("MKLINK EXIT CODE:", result.returncode)

        if result.stdout:
            print(result.stdout.strip())

        if result.stderr:
            print(result.stderr.strip())

        assert result.returncode == 0, (
            "Could not create junction"
        )

        print("\n=== INSPECT NORMAL FILE HANDLE ===")

        normal_handle = open_native(lock_file)

        try:
            attrs, normal_id = get_info(normal_handle)

            print("NORMAL ATTRIBUTES:", hex(attrs))
            print("NORMAL FILE ID:", normal_id)

            assert not (attrs & FILE_ATTRIBUTE_REPARSE_POINT)

            print("NORMAL FILE: ACCEPTED")

        finally:
            kernel32.CloseHandle(normal_handle)

        print("\n=== INSPECT JUNCTION HANDLE ===")

        junction_handle = open_native(
            junction,
            directory=True,
        )

        try:
            attrs, junction_id = get_info(junction_handle)

            print("JUNCTION ATTRIBUTES:", hex(attrs))
            print("JUNCTION FILE ID:", junction_id)

            assert attrs & FILE_ATTRIBUTE_REPARSE_POINT, (
                "Junction was not detected as a reparse point"
            )

            print("JUNCTION: REPARSE POINT DETECTED")

        finally:
            kernel32.CloseHandle(junction_handle)

    print("\nNATIVE HANDLE REPARSE TEST: PASSED")


if __name__ == "__main__":
    main()
