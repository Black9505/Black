import ctypes
import os
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
FILE_SHARE_DELETE = 4
OPEN_EXISTING = 3
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", wintypes.DWORD),
        ("ftCreationTime", FILETIME),
        ("ftLastAccessTime", FILETIME),
        ("ftLastWriteTime", FILETIME),
        ("dwVolumeSerialNumber", wintypes.DWORD),
        ("nFileSizeHigh", wintypes.DWORD),
        ("nFileSizeLow", wintypes.DWORD),
        ("nNumberOfLinks", wintypes.DWORD),
        ("nFileIndexHigh", wintypes.DWORD),
        ("nFileIndexLow", wintypes.DWORD),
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


def file_identity(handle):
    info = BY_HANDLE_FILE_INFORMATION()

    if not kernel32.GetFileInformationByHandle(
        handle,
        ctypes.byref(info),
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    index = (
        (int(info.nFileIndexHigh) << 32)
        | int(info.nFileIndexLow)
    )

    return {
        "volume": int(info.dwVolumeSerialNumber),
        "file_index": index,
        "attributes": int(info.dwFileAttributes),
    }


def open_path_no_follow(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    return handle


def main():
    module_path = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(module_path.parent))
    import durable_journal_v23 as journal

    print("=== WINDOWS API AVAILABILITY ===")
    print("CreateFileW:", bool(kernel32.CreateFileW))
    print("GetFileInformationByHandle:",
          bool(kernel32.GetFileInformationByHandle))

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "root"
        root.mkdir()

        normal_file = root / ".identity.lock"
        normal_file.write_bytes(b"\0")

        print("\n=== NORMAL FILE IDENTITY ===")

        fd = os.open(normal_file, os.O_RDWR)
        path_handle = None

        try:
            fd_handle = wintypes.HANDLE(
                ctypes.c_void_p(
                    __import__("msvcrt").get_osfhandle(fd)
                ).value
            )

            path_handle = open_path_no_follow(normal_file)

            from_fd = file_identity(fd_handle)
            from_path = file_identity(path_handle)

            print("FD IDENTITY:", from_fd)
            print("PATH IDENTITY:", from_path)
            print("IDENTITIES MATCH:", (
                from_fd["volume"] == from_path["volume"]
                and from_fd["file_index"] == from_path["file_index"]
            ))

            assert from_fd["volume"] == from_path["volume"]
            assert from_fd["file_index"] == from_path["file_index"]

        finally:
            if path_handle is not None:
                kernel32.CloseHandle(path_handle)
            os.close(fd)

        print("\n=== JUNCTION HANDLE IDENTITY ===")

        target = base / "target"
        target.mkdir()
        junction = root / "junction"

        import subprocess
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J",
             str(junction), str(target)],
            capture_output=True,
            text=True,
            errors="replace",
        )

        if result.returncode != 0:
            print("JUNCTION TEST: SKIPPED")
            print("MKLINK EXIT:", result.returncode)
        else:
            handle = open_path_no_follow(junction)
            try:
                info = file_identity(handle)
                print("JUNCTION IDENTITY:", info)
                is_reparse = bool(info["attributes"] & 0x400)
                print("HANDLE REPARSE FLAG:", is_reparse)
                assert is_reparse
                print("JUNCTION HANDLE TEST: PASSED")
            finally:
                kernel32.CloseHandle(handle)

    print("\nWINDOWS HANDLE IDENTITY TEST: PASSED")


if __name__ == "__main__":
    main()
