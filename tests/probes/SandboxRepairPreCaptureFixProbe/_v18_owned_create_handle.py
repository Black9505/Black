import ctypes
import os
from ctypes import wintypes
from pathlib import Path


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


class FILE_DISPOSITION_INFO(ctypes.Structure):
    _fields_ = [("DeleteFile", wintypes.BOOL)]


class OwnedCreateHandle:
    """Exclusive Windows file ownership through one retained native handle."""

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    DELETE = 0x00010000
    CREATE_NEW = 1
    FILE_ATTRIBUTE_NORMAL = 0x00000080
    FILE_BEGIN = 0
    FILE_DISPOSITION_INFO_CLASS = 4
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    _kernel32 = None

    @classmethod
    def _api(cls):
        if os.name != "nt":
            raise OSError("OwnedCreateHandle requires Windows")

        if cls._kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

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

            kernel32.WriteFile.argtypes = [
                wintypes.HANDLE,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            kernel32.WriteFile.restype = wintypes.BOOL

            kernel32.ReadFile.argtypes = [
                wintypes.HANDLE,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            kernel32.ReadFile.restype = wintypes.BOOL

            kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
            kernel32.FlushFileBuffers.restype = wintypes.BOOL

            kernel32.SetFilePointerEx.argtypes = [
                wintypes.HANDLE,
                ctypes.c_longlong,
                ctypes.POINTER(ctypes.c_longlong),
                wintypes.DWORD,
            ]
            kernel32.SetFilePointerEx.restype = wintypes.BOOL

            kernel32.GetFileInformationByHandle.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
            ]
            kernel32.GetFileInformationByHandle.restype = wintypes.BOOL

            kernel32.SetFileInformationByHandle.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            kernel32.SetFileInformationByHandle.restype = wintypes.BOOL

            cls._kernel32 = kernel32

        return cls._kernel32

    @staticmethod
    def _check(result, operation):
        if not result:
            error = ctypes.get_last_error()
            if not error:
                error = 1
            raise OSError(
                error,
                f"{operation} failed: {ctypes.FormatError(error)}",
            )

    def __init__(self, target):
        self.path = Path(target)
        self.handle = None

        raw = self._api().CreateFileW(
            str(self.path),
            self.GENERIC_READ | self.GENERIC_WRITE | self.DELETE,
            0,
            None,
            self.CREATE_NEW,
            self.FILE_ATTRIBUTE_NORMAL,
            None,
        )

        if raw is None:
            error = ctypes.get_last_error() or 1
            raise OSError(
                error,
                f"CreateFileW failed: {ctypes.FormatError(error)}",
            )

        value = int(raw) if isinstance(raw, int) else raw.value

        if value is None or value == self.INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error() or 1
            raise OSError(
                error,
                f"CreateFileW failed: {ctypes.FormatError(error)}",
            )

        self.handle = value

    def _require_handle(self):
        if self.handle is None:
            raise OSError("Owned file handle is closed")
        return self.handle

    def identity(self):
        info = BY_HANDLE_FILE_INFORMATION()

        self._check(
            self._api().GetFileInformationByHandle(
                self._require_handle(),
                ctypes.byref(info),
            ),
            "GetFileInformationByHandle",
        )

        return (
            int(info.dwVolumeSerialNumber),
            int(info.nFileIndexHigh),
            int(info.nFileIndexLow),
        )

    def write_all(self, data):
        view = memoryview(data)
        offset = 0

        while offset < len(view):
            chunk = bytes(view[offset:offset + 65536])
            buffer = ctypes.create_string_buffer(chunk)
            written = wintypes.DWORD()

            self._check(
                self._api().WriteFile(
                    self._require_handle(),
                    buffer,
                    len(chunk),
                    ctypes.byref(written),
                    None,
                ),
                "WriteFile",
            )

            count = int(written.value)
            if count <= 0 or count > len(chunk):
                raise OSError(f"WriteFile invalid progress: {count}")

            offset += count

    def flush(self):
        self._check(
            self._api().FlushFileBuffers(self._require_handle()),
            "FlushFileBuffers",
        )

    def read_all(self):
        handle = self._require_handle()
        info = BY_HANDLE_FILE_INFORMATION()

        self._check(
            self._api().GetFileInformationByHandle(
                handle,
                ctypes.byref(info),
            ),
            "GetFileInformationByHandle",
        )

        size = (int(info.nFileSizeHigh) << 32) | int(info.nFileSizeLow)

        self._check(
            self._api().SetFilePointerEx(
                handle, 0, None, self.FILE_BEGIN
            ),
            "SetFilePointerEx",
        )

        chunks = []
        remaining = size

        while remaining:
            amount = min(remaining, 65536)
            buffer = ctypes.create_string_buffer(amount)
            received = wintypes.DWORD()

            self._check(
                self._api().ReadFile(
                    handle,
                    buffer,
                    amount,
                    ctypes.byref(received),
                    None,
                ),
                "ReadFile",
            )

            count = int(received.value)
            if count <= 0 or count > amount:
                raise OSError(f"ReadFile invalid progress: {count}")

            chunks.append(buffer.raw[:count])
            remaining -= count

        return b"".join(chunks)

    def mark_delete(self):
        info = FILE_DISPOSITION_INFO()
        info.DeleteFile = True

        self._check(
            self._api().SetFileInformationByHandle(
                self._require_handle(),
                self.FILE_DISPOSITION_INFO_CLASS,
                ctypes.byref(info),
                ctypes.sizeof(info),
            ),
            "SetFileInformationByHandle(FileDispositionInfo)",
        )

    def close(self):
        if self.handle is None:
            return

        handle = self.handle

        # Keep the reference unless Windows confirms successful closure.
        self._check(
            self._api().CloseHandle(handle),
            "CloseHandle",
        )

        self.handle = None
