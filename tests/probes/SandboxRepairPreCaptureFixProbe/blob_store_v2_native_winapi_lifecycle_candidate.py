
"""Experimental Windows Native API adapter for isolated BlobStore tests.

This module is not a complete filesystem security boundary.
It requires 64-bit Windows and must be tested before integration.
"""

import ctypes
import os
from ctypes import wintypes


class NativeAPIError(RuntimeError):
    pass


if os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8:
    raise RuntimeError("This adapter requires 64-bit Windows")


NTDLL = ctypes.WinDLL("ntdll")
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)

HANDLE = wintypes.HANDLE
ULONG = wintypes.ULONG
ULONG_PTR = ctypes.c_size_t
NTSTATUS = ctypes.c_long


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", wintypes.LPWSTR),
    ]


class OBJECT_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Length", ULONG),
        ("RootDirectory", HANDLE),
        ("ObjectName", ctypes.POINTER(UNICODE_STRING)),
        ("Attributes", ULONG),
        ("SecurityDescriptor", ctypes.c_void_p),
        ("SecurityQualityOfService", ctypes.c_void_p),
    ]


class IO_STATUS_BLOCK(ctypes.Structure):
    _fields_ = [
        ("Status", ctypes.c_void_p),
        ("Information", ULONG_PTR),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ULONG),
        ("dwHighDateTime", ULONG),
    ]


class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", ULONG),
        ("ftCreationTime", FILETIME),
        ("ftLastAccessTime", FILETIME),
        ("ftLastWriteTime", FILETIME),
        ("dwVolumeSerialNumber", ULONG),
        ("nFileSizeHigh", ULONG),
        ("nFileSizeLow", ULONG),
        ("nNumberOfLinks", ULONG),
        ("nFileIndexHigh", ULONG),
        ("nFileIndexLow", ULONG),
    ]


INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
DELETE = 0x00010000
SYNCHRONIZE = 0x00100000
FILE_READ_ATTRIBUTES = 0x00000080
FILE_TRAVERSE = 0x00000020
FILE_ADD_FILE = 0x00000002

FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
FILE_SHARE_DELETE = 0x00000004

OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000

FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400

OBJ_CASE_INSENSITIVE = 0x40
FILE_CREATE = 2
FILE_NON_DIRECTORY_FILE = 0x40
FILE_SYNCHRONOUS_IO_NONALERT = 0x20

FILE_RENAME_INFORMATION_CLASS = 10
FILE_DISPOSITION_INFORMATION_CLASS = 13

STATUS_SUCCESS = 0x00000000
STATUS_OBJECT_NAME_COLLISION = 0xC0000035
STATUS_SHARING_VIOLATION = 0xC0000043


def _status_value(status):
    return int(status) & 0xFFFFFFFF


def _check_status(status, operation):
    value = _status_value(status)
    if value != STATUS_SUCCESS:
        raise NativeAPIError(
            f"{operation} failed with NTSTATUS 0x{value:08X}"
        )


def _configure_api():
    KERNEL32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, HANDLE,
    ]
    KERNEL32.CreateFileW.restype = HANDLE

    KERNEL32.GetFileInformationByHandle.argtypes = [
        HANDLE, ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
    ]
    KERNEL32.GetFileInformationByHandle.restype = wintypes.BOOL

    KERNEL32.CloseHandle.argtypes = [HANDLE]
    KERNEL32.CloseHandle.restype = wintypes.BOOL

    NTDLL.NtCreateFile.argtypes = [
        ctypes.POINTER(HANDLE), ULONG, ctypes.POINTER(OBJECT_ATTRIBUTES),
        ctypes.POINTER(IO_STATUS_BLOCK), ctypes.c_void_p, ULONG, ULONG,
        ULONG, ULONG, ctypes.c_void_p, ULONG,
    ]
    NTDLL.NtCreateFile.restype = NTSTATUS

    NTDLL.NtWriteFile.argtypes = [
        HANDLE, HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(IO_STATUS_BLOCK), ctypes.c_void_p, ULONG,
        ctypes.c_void_p, ctypes.c_void_p,
    ]
    NTDLL.NtWriteFile.restype = NTSTATUS

    NTDLL.NtReadFile.argtypes = [
        HANDLE, HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(IO_STATUS_BLOCK), ctypes.c_void_p, ULONG,
        ctypes.c_void_p, ctypes.c_void_p,
    ]
    NTDLL.NtReadFile.restype = NTSTATUS

    NTDLL.NtFlushBuffersFile.argtypes = [
        HANDLE, ctypes.POINTER(IO_STATUS_BLOCK),
    ]
    NTDLL.NtFlushBuffersFile.restype = NTSTATUS

    NTDLL.NtSetInformationFile.argtypes = [
        HANDLE, ctypes.POINTER(IO_STATUS_BLOCK),
        ctypes.c_void_p, ULONG, ULONG,
    ]
    NTDLL.NtSetInformationFile.restype = NTSTATUS


_configure_api()


def close_handle(handle):
    if isinstance(handle, ctypes.c_void_p):
        handle = handle.value

    if (
        isinstance(handle, bool)
        or not isinstance(handle, int)
        or handle in (0, -1, INVALID_HANDLE_VALUE)
    ):
        raise NativeAPIError("CloseHandle received invalid HANDLE")

    if not KERNEL32.CloseHandle(handle):
        error = ctypes.get_last_error()
        raise NativeAPIError(f"CloseHandle failed: WinError {error}")


def file_info(handle):
    info = BY_HANDLE_FILE_INFORMATION()
    if not KERNEL32.GetFileInformationByHandle(
        handle, ctypes.byref(info)
    ):
        error = ctypes.get_last_error()
        raise NativeAPIError(
            f"GetFileInformationByHandle failed: WinError {error}"
        )

    return {
        "attributes": int(info.dwFileAttributes),
        "is_directory": bool(
            info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY
        ),
        "is_reparse": bool(
            info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT
        ),
        "links": int(info.nNumberOfLinks),
        "volume_serial": int(info.dwVolumeSerialNumber),
        "file_id": (
            int(info.nFileIndexHigh) << 32
        ) | int(info.nFileIndexLow),
        "size": (
            int(info.nFileSizeHigh) << 32
        ) | int(info.nFileSizeLow),
    }


def open_directory(path):
    handle = KERNEL32.CreateFileW(
        os.fspath(path),
        FILE_READ_ATTRIBUTES | FILE_TRAVERSE | FILE_ADD_FILE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        raise NativeAPIError(
            f"Opening directory failed: WinError {error}"
        )

    try:
        info = file_info(handle)
        if not info["is_directory"] or info["is_reparse"]:
            raise NativeAPIError(
                "Directory HANDLE is not an ordinary directory"
            )
        return handle
    except BaseException as primary_error:
        try:
            close_handle(handle)
        except BaseException as close_error:
            raise BaseExceptionGroup(
                "Directory validation and HANDLE cleanup both failed",
                [primary_error, close_error],
            ) from None
        raise


def _make_object_attributes(directory_handle, basename):
    if not isinstance(basename, str) or not basename:
        raise ValueError("basename must be a non-empty string")

    if (
        basename in (".", "..")
        or "\\" in basename
        or "/" in basename
        or ":" in basename
        or "\x00" in basename
    ):
        raise ValueError("basename must be a simple file name")

    encoded = basename.encode("utf-16-le")
    if len(encoded) > 65532:
        raise ValueError("basename is too long")

    name_buffer = ctypes.create_unicode_buffer(basename)
    unicode_name = UNICODE_STRING(
        len(encoded),
        len(encoded) + 2,
        ctypes.cast(name_buffer, wintypes.LPWSTR),
    )

    attributes = OBJECT_ATTRIBUTES()
    attributes.Length = ctypes.sizeof(OBJECT_ATTRIBUTES)
    attributes.RootDirectory = directory_handle
    attributes.ObjectName = ctypes.pointer(unicode_name)
    attributes.Attributes = OBJ_CASE_INSENSITIVE

    return attributes, name_buffer, unicode_name


def create_relative_file(directory_handle, basename):
    attributes, name_buffer, unicode_name = (
        _make_object_attributes(directory_handle, basename)
    )

    handle = HANDLE()
    iosb = IO_STATUS_BLOCK()

    status = NTDLL.NtCreateFile(
        ctypes.byref(handle),
        GENERIC_READ | GENERIC_WRITE | DELETE | SYNCHRONIZE,
        ctypes.byref(attributes),
        ctypes.byref(iosb),
        None,
        0x80,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        FILE_CREATE,
        FILE_NON_DIRECTORY_FILE | FILE_SYNCHRONOUS_IO_NONALERT,
        None,
        0,
    )

    _check_status(status, "NtCreateFile")
    return handle.value


def write_all(handle, data):
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    total = 0
    view = memoryview(data)

    while total < len(data):
        chunk = bytes(view[total:total + 1024 * 1024])
        buffer = ctypes.create_string_buffer(chunk)
        iosb = IO_STATUS_BLOCK()

        status = NTDLL.NtWriteFile(
            handle, None, None, None, ctypes.byref(iosb),
            buffer, len(chunk), None, None,
        )
        _check_status(status, "NtWriteFile")

        written = int(iosb.Information)
        if written <= 0 or written > len(chunk):
            raise NativeAPIError("NtWriteFile returned invalid byte count")
        total += written

    return total


def read_at(handle, offset, length):
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if isinstance(length, bool) or not isinstance(length, int) or length < 0:
        raise ValueError("length must be a non-negative integer")

    output = bytearray()
    position = offset

    while len(output) < length:
        request = min(length - len(output), 1024 * 1024)
        buffer = ctypes.create_string_buffer(request)
        iosb = IO_STATUS_BLOCK()
        file_offset = ctypes.c_longlong(position)

        status = NTDLL.NtReadFile(
            handle, None, None, None, ctypes.byref(iosb),
            buffer, request, ctypes.byref(file_offset), None,
        )
        _check_status(status, "NtReadFile")

        received = int(iosb.Information)
        if received <= 0 or received > request:
            raise NativeAPIError("NtReadFile returned invalid byte count")

        output.extend(buffer.raw[:received])
        position += received

    return bytes(output)


def flush_file(handle):
    iosb = IO_STATUS_BLOCK()
    status = NTDLL.NtFlushBuffersFile(handle, ctypes.byref(iosb))
    _check_status(status, "NtFlushBuffersFile")


def rename_relative_no_replace(handle, directory_handle, new_basename):
    attributes, name_buffer, unicode_name = (
        _make_object_attributes(directory_handle, new_basename)
    )
    del attributes

    encoded = new_basename.encode("utf-16-le")
    raw = ctypes.create_string_buffer(20 + len(encoded))

    # x64 FILE_RENAME_INFORMATION:
    # BOOLEAN ReplaceIfExists at offset 0
    # padding to RootDirectory at offset 8
    # HANDLE RootDirectory at offset 8
    # ULONG FileNameLength at offset 16
    # WCHAR FileName at offset 20
    ctypes.memset(raw, 0, ctypes.sizeof(raw))
    ctypes.c_void_p.from_buffer(raw, 8).value = (
        ctypes.cast(directory_handle, ctypes.c_void_p).value
    )
    ctypes.c_ulong.from_buffer(raw, 16).value = len(encoded)
    ctypes.memmove(
        ctypes.addressof(raw) + 20,
        encoded,
        len(encoded),
    )

    iosb = IO_STATUS_BLOCK()
    status = NTDLL.NtSetInformationFile(
        handle,
        ctypes.byref(iosb),
        raw,
        20 + len(encoded),
        FILE_RENAME_INFORMATION_CLASS,
    )

    value = _status_value(status)
    if value == STATUS_OBJECT_NAME_COLLISION:
        return False
    _check_status(status, "NtSetInformationFile(FileRenameInformation)")
    return True


def delete_by_handle(handle):
    disposition = ctypes.c_ubyte(1)
    iosb = IO_STATUS_BLOCK()

    status = NTDLL.NtSetInformationFile(
        handle,
        ctypes.byref(iosb),
        ctypes.byref(disposition),
        ctypes.sizeof(disposition),
        FILE_DISPOSITION_INFORMATION_CLASS,
    )
    _check_status(status, "NtSetInformationFile(FileDispositionInformation)")
