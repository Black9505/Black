import ctypes
import msvcrt
import os
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000

FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002

OPEN_ALWAYS = 4
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000

FILE_ATTRIBUTE_DIRECTORY = 0x00000010
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400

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


class NativeLockError(RuntimeError):
    pass


def _raise_last_error(operation):
    error = ctypes.get_last_error()
    raise NativeLockError(
        f"{operation} failed: {ctypes.WinError(error)}"
    )


def _open_native_fd(path):
    path = Path(path)

    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_ALWAYS,
        FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        _raise_last_error("CreateFileW")

    transferred = False

    try:
        info = BY_HANDLE_FILE_INFORMATION()

        if not kernel32.GetFileInformationByHandle(
            handle,
            ctypes.byref(info),
        ):
            _raise_last_error("GetFileInformationByHandle")

        attributes = int(info.attributes)

        if attributes & FILE_ATTRIBUTE_REPARSE_POINT:
            raise NativeLockError(
                f"Lock path is a reparse point: {path}"
            )

        if attributes & FILE_ATTRIBUTE_DIRECTORY:
            raise NativeLockError(
                f"Lock path is a directory: {path}"
            )

        fd = msvcrt.open_osfhandle(
            int(handle),
            os.O_RDWR | os.O_BINARY,
        )

        transferred = True
        return fd

    finally:
        if not transferred:
            kernel32.CloseHandle(handle)


@contextmanager
def exclusive_native_lock(path):
    fd = _open_native_fd(path)
    locked = False

    try:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        locked = True

        if os.fstat(fd).st_size == 0:
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, b"\0")
            os.fsync(fd)

        os.lseek(fd, 0, os.SEEK_SET)
        yield fd

    finally:
        try:
            if locked:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(fd)
