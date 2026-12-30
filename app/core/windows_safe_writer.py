"""Experimental handle-relative Windows project writer.

Local drive paths only. Not yet integrated into ProjectBuilder.
"""

from __future__ import annotations

import ctypes
import ntpath
import os
import re
import sys
from ctypes import wintypes
from typing import Any
from pathlib import Path


def _require_windows() -> None:
    """Raise OSError if not on Windows."""
    if os.name != "nt":
        raise OSError("Windows is required")


_ntdll = None
_kernel32 = None


def _get_ntdll() -> ctypes.WinDLL:
    global _ntdll
    if _ntdll is None:
        _require_windows()
        _ntdll = ctypes.WinDLL("ntdll")
    return _ntdll


def _get_kernel32() -> ctypes.WinDLL:
    global _kernel32
    if _kernel32 is None:
        _require_windows()
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    return _kernel32


HANDLE = wintypes.HANDLE
ULONG = wintypes.ULONG
ACCESS_MASK = wintypes.DWORD
NTSTATUS = ctypes.c_long

OBJ_CASE_INSENSITIVE = 0x40
OBJ_DONT_REPARSE = 0x1000

FILE_LIST_DIRECTORY = 0x0001
FILE_ADD_FILE = 0x0002
FILE_ADD_SUBDIRECTORY = 0x0004
FILE_TRAVERSE = 0x0020
FILE_READ_ATTRIBUTES = 0x0080
DELETE = 0x00010000
SYNCHRONIZE = 0x00100000
GENERIC_WRITE = 0x40000000

FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2

FILE_OPEN = 1
FILE_CREATE = 2

FILE_DIRECTORY_FILE = 0x1
FILE_NON_DIRECTORY_FILE = 0x40
FILE_SYNCHRONOUS_IO_NONALERT = 0x20
FILE_OPEN_REPARSE_POINT = 0x00200000

FILE_ATTRIBUTE_NORMAL = 0x80
FILE_DISPOSITION_INFORMATION = 13

STATUS_SUCCESS = 0
STATUS_OBJECT_NAME_COLLISION = 0xC0000035


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_wchar_p),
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
        ("Information", ctypes.c_size_t),
    ]


class FILE_DISPOSITION_INFORMATION_STRUCT(ctypes.Structure):
    _fields_ = [("DeleteFile", ctypes.c_ubyte)]


_get_ntdll().NtCreateFile.argtypes = [
    ctypes.POINTER(HANDLE),
    ACCESS_MASK,
    ctypes.POINTER(OBJECT_ATTRIBUTES),
    ctypes.POINTER(IO_STATUS_BLOCK),
    ctypes.c_void_p,
    ULONG,
    ULONG,
    ULONG,
    ULONG,
    ctypes.c_void_p,
    ULONG,
]
_get_ntdll().NtCreateFile.restype = NTSTATUS

_get_ntdll().NtSetInformationFile.argtypes = [
    HANDLE,
    ctypes.POINTER(IO_STATUS_BLOCK),
    ctypes.c_void_p,
    ULONG,
    ULONG,
]
_get_ntdll().NtSetInformationFile.restype = NTSTATUS

_get_ntdll().NtClose.argtypes = [HANDLE]
_get_ntdll().NtClose.restype = NTSTATUS

_get_kernel32().WriteFile.argtypes = [
    HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_get_kernel32().WriteFile.restype = wintypes.BOOL


def _check(status: Any, operation: str) -> None:
    value = int(status) & 0xFFFFFFFF
    if value != STATUS_SUCCESS:
        raise OSError(f"{operation} failed: NTSTATUS 0x{value:08X}")


def _nt_open(
    name: str,
    parent: HANDLE | None = None,
    disposition: int = FILE_OPEN,
    directory: bool = True,
    directory_access: int | None = None,
) -> HANDLE:
    buffer = ctypes.create_unicode_buffer(name)
    unicode_name = UNICODE_STRING(
        len(name) * 2,
        len(name) * 2 + 2,
        ctypes.cast(buffer, ctypes.c_wchar_p),
    )
    attributes = OBJECT_ATTRIBUTES(
        ctypes.sizeof(OBJECT_ATTRIBUTES),
        parent,
        ctypes.pointer(unicode_name),
        OBJ_CASE_INSENSITIVE | OBJ_DONT_REPARSE,
        None,
        None,
    )
    iosb = IO_STATUS_BLOCK()
    result = HANDLE()

    if directory:
        access = (
            FILE_LIST_DIRECTORY
            | FILE_ADD_FILE
            | FILE_ADD_SUBDIRECTORY
            | FILE_TRAVERSE
            | FILE_READ_ATTRIBUTES
            | DELETE
            | SYNCHRONIZE
        )
        if directory_access is not None:
            access = directory_access
        options = FILE_DIRECTORY_FILE | FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT
    else:
        access = GENERIC_WRITE | DELETE | SYNCHRONIZE
        options = FILE_NON_DIRECTORY_FILE | FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT

    status = _get_ntdll().NtCreateFile(
        ctypes.byref(result),
        access,
        ctypes.byref(attributes),
        ctypes.byref(iosb),
        None,
        FILE_ATTRIBUTE_NORMAL,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        disposition,
        options,
        None,
        0,
    )
    value = int(status) & 0xFFFFFFFF
    if value == STATUS_OBJECT_NAME_COLLISION and disposition == FILE_CREATE:
        raise FileExistsError(f"An item with this name already exists: {name!r}")
    _check(status, f"NtCreateFile({name!r})")
    return result


def _close(handle: HANDLE) -> None:
    if handle:
        status = _get_ntdll().NtClose(handle)
        _check(status, "NtClose")


def _delete_and_close(handle: HANDLE) -> tuple[BaseException | None, BaseException | None]:
    delete_error = None
    close_error = None

    info = FILE_DISPOSITION_INFORMATION_STRUCT(1)
    iosb = IO_STATUS_BLOCK()

    try:
        status = _get_ntdll().NtSetInformationFile(
            handle,
            ctypes.byref(iosb),
            ctypes.byref(info),
            ctypes.sizeof(info),
            FILE_DISPOSITION_INFORMATION,
        )
        _check(status, "NtSetInformationFile(delete)")
    except Exception as error:
        delete_error = error

    try:
        _close(handle)
    except Exception as error:
        close_error = error

    return delete_error, close_error


def _remove_junction_if_present(parent_handle: HANDLE, name: str) -> bool:
    """Remove only a verified mount-point reparse point relative to parent."""
    buffer = ctypes.create_unicode_buffer(name)
    unicode_name = UNICODE_STRING(
        len(name) * 2,
        len(name) * 2 + 2,
        ctypes.cast(buffer, ctypes.c_wchar_p),
    )
    attributes = OBJECT_ATTRIBUTES(
        ctypes.sizeof(OBJECT_ATTRIBUTES),
        parent_handle,
        ctypes.pointer(unicode_name),
        OBJ_CASE_INSENSITIVE,
        None,
        None,
    )

    iosb = IO_STATUS_BLOCK()
    result = HANDLE()

    FILE_SHARE_DELETE_LOCAL = 0x4
    FILE_OPEN_REPARSE_POINT_LOCAL = 0x00200000
    FILE_DIRECTORY_FILE_LOCAL = 0x1
    FILE_OPEN_LOCAL = 1

    access = DELETE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
    share = FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE_LOCAL
    options = FILE_DIRECTORY_FILE_LOCAL | FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT_LOCAL

    status = _get_ntdll().NtCreateFile(
        ctypes.byref(result),
        access,
        ctypes.byref(attributes),
        ctypes.byref(iosb),
        None,
        FILE_ATTRIBUTE_NORMAL,
        share,
        FILE_OPEN_LOCAL,
        options,
        None,
        0,
    )
    _check(status, f"NtCreateFile(open reparse point {name!r})")

    handle = result

    class FILE_ATTRIBUTE_TAG_INFORMATION_STRUCT(ctypes.Structure):
        _fields_ = [
            ("FileAttributes", wintypes.DWORD),
            ("ReparseTag", wintypes.DWORD),
        ]

    _get_ntdll().NtQueryInformationFile.argtypes = [
        HANDLE,
        ctypes.POINTER(IO_STATUS_BLOCK),
        ctypes.c_void_p,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    _get_ntdll().NtQueryInformationFile.restype = NTSTATUS

    try:
        tag_info = FILE_ATTRIBUTE_TAG_INFORMATION_STRUCT()
        query_iosb = IO_STATUS_BLOCK()

        status = _get_ntdll().NtQueryInformationFile(
            handle,
            ctypes.byref(query_iosb),
            ctypes.byref(tag_info),
            ctypes.sizeof(tag_info),
            35,  # FileAttributeTagInformation
        )
        _check(status, "NtQueryInformationFile(FileAttributeTagInformation)")

        FILE_ATTRIBUTE_REPARSE_POINT_LOCAL = 0x400
        IO_REPARSE_TAG_MOUNT_POINT_LOCAL = 0xA0000003

        if not (tag_info.FileAttributes & FILE_ATTRIBUTE_REPARSE_POINT_LOCAL):
            return False

        if tag_info.ReparseTag != IO_REPARSE_TAG_MOUNT_POINT_LOCAL:
            return False

        delete_error, close_error = _delete_and_close(handle)
        handle = None

        if delete_error is not None:
            raise delete_error
        if close_error is not None:
            raise close_error

        return True

    finally:
        if handle:
            _close(handle)


def _close_tracked(handles: list[HANDLE], operation: str, uncertain_handles: list[HANDLE]) -> list[str]:
    errors = []

    i = 0
    while i < len(handles):
        handle = handles[i]
        try:
            _close(handle)
        except Exception as error:
            errors.append(f"{operation}: {error}")
            uncertain_handles.append(handle)
        # Remove from handles regardless of success/failure
        handles.pop(i)

    return errors


def _path_parts(path: str) -> tuple[str, list[str]]:
    raw = os.fspath(path)

    if not isinstance(raw, str):
        raise TypeError("Workspace path must be a string path")

    if not raw or "\x00" in raw or "/" in raw:
        raise ValueError("Invalid workspace path")

    if raw.startswith("\\\\"):
        raise ValueError("UNC and device namespace paths are forbidden")

    drive, tail = ntpath.splitdrive(raw)

    if not re.fullmatch(r"[A-Za-z]:", drive) or not tail.startswith("\\") or tail.startswith("\\\\"):
        raise ValueError("Only absolute local drive paths are supported")

    if tail == "\\":
        return drive, []

    raw_parts = tail[1:].split("\\")

    if any(part in ("", ".", "..") for part in raw_parts):
        raise ValueError("Invalid workspace path component")

    for part in raw_parts:
        if (
            part.endswith((".", " "))
            or any(ord(char) < 32 or ord(char) == 127 for char in part)
            or re.search(r'[<>:"|?*]', part)
            or part.split(".", 1)[0].rstrip(" ").upper()
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                "COM1",
                "COM2",
                "COM3",
                "COM4",
                "COM5",
                "COM6",
                "COM7",
                "COM8",
                "COM9",
                "LPT1",
                "LPT2",
                "LPT3",
                "LPT4",
                "LPT5",
                "LPT6",
                "LPT7",
                "LPT8",
                "LPT9",
            }
        ):
            raise ValueError("Invalid workspace path component")

    return drive, raw_parts


def _open_workspace(path: str, uncertain_handles: list[HANDLE] | None = None) -> tuple[HANDLE, list[HANDLE]]:
    drive, parts = _path_parts(path)
    handles = []
    if uncertain_handles is None:
        uncertain_handles = []

    traverse_access = FILE_TRAVERSE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
    workspace_access = traverse_access | FILE_ADD_SUBDIRECTORY

    try:
        root_access = traverse_access
        if not parts:
            root_access = workspace_access

        current = _nt_open(
            "\\??\\" + drive + "\\",
            directory=True,
            directory_access=root_access,
        )
        handles.append(current)

        for index, part in enumerate(parts):
            access = workspace_access if index == len(parts) - 1 else traverse_access
            current = _nt_open(
                part,
                current,
                FILE_OPEN,
                True,
                directory_access=access,
            )
            handles.append(current)

        return current, handles
    except Exception as original_error:
        cleanup_errors = []

        for handle in reversed(handles):
            try:
                _close(handle)
            except Exception as cleanup_error:
                uncertain_handles.append(handle)
                cleanup_errors.append(str(cleanup_error))

        if cleanup_errors:
            raise RuntimeError(
                f"Workspace opening failed: {original_error}; "
                f"workspace handle cleanup errors: {cleanup_errors}; "
                f"uncertain handles: {len(uncertain_handles)}"
            ) from original_error

        raise


def _safe_file_parts(name: str) -> list[str]:
    if not isinstance(name, str) or not name:
        raise ValueError("File path must be a non-empty string")

    if name.startswith(("/", "\\")) or ":" in name or "\x00" in name:
        raise ValueError(f"Unsafe file path: {name!r}")

    parts = re.split(r"[\\/]", name)

    if any(
        part in ("", ".", "..")
        or part.endswith((".", " "))
        or re.search(r'[<>:"|?*]', part)
        or re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part, re.I)
        for part in parts
    ):
        raise ValueError(f"Unsafe Windows path component: {name!r}")

    return parts


def create_project_secure(workspace_root: str | Path, project_name: str, files: dict[str, str]) -> dict[str, Any]:
    """Create a project without following reparse points during traversal."""
    if not isinstance(project_name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", project_name):
        raise ValueError("Invalid project name")

    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty dictionary")

    workspace_path = os.fspath(workspace_root)
    project_path = ntpath.join(workspace_path, project_name)

    prepared = []
    seen = set()

    for name, content in files.items():
        parts = _safe_file_parts(name)
        key = "/".join(parts).casefold()

        if key in seen:
            raise ValueError("Duplicate file path")
        seen.add(key)

        if not isinstance(content, str):
            raise TypeError(f"File content must be text: {name}")

        prepared.append((parts, content.encode("utf-8")))

    keys = list(seen)
    for key in keys:
        if any(other.startswith(key + "/") for other in keys):
            raise ValueError("File path conflicts with another file path")

    uncertain_handles = []
    pre_existing = set(os.listdir(workspace_path))
    workspace_handle, workspace_handles = _open_workspace(workspace_path, uncertain_handles)

    project_handle = None
    directory_handles = []
    file_handles = []
    directory_map = {}
    writes_complete = False

    try:
        project_handle = _nt_open(project_name, workspace_handle, FILE_CREATE, True)
        directory_handles.append(project_handle)
        directory_map[()] = project_handle

        for parts, data in prepared:
            parent_parts = ()
            parent_handle = project_handle

            for component in parts[:-1]:
                next_parts = parent_parts + (component,)

                if next_parts not in directory_map:
                    try:
                        child = _nt_open(component, parent_handle, FILE_CREATE, True)
                    except FileExistsError:
                        # If the name existed before the operation started,
                        # it is a user junction and must not be removed.
                        if component in pre_existing:
                            raise
                        # A concurrent junction may have appeared after the
                        # project root was created. Remove only a verified
                        # mount-point reparse object, never its target.
                        _remove_junction_if_present(parent_handle, component)
                        raise

                    directory_handles.append(child)
                    directory_map[next_parts] = child

                parent_handle = directory_map[next_parts]
                parent_parts = next_parts

            file_handle = _nt_open(parts[-1], parent_handle, FILE_CREATE, False)
            file_handles.append(file_handle)

            offset = 0
            while offset < len(data):
                chunk = data[offset:]
                buffer = ctypes.create_string_buffer(chunk)
                written = wintypes.DWORD()

                ok = _get_kernel32().WriteFile(
                    file_handle,
                    buffer,
                    len(chunk),
                    ctypes.byref(written),
                    None,
                )
                if not ok:
                    raise ctypes.WinError(ctypes.get_last_error())
                if written.value == 0:
                    raise OSError("WriteFile returned zero bytes")
                offset += written.value

        # From this point onward, all requested file contents have been written.
        # A later handle-close failure must not trigger a misleading rollback.
        writes_complete = True

        close_errors = []
        close_errors.extend(_close_tracked(file_handles, "Closing project files", uncertain_handles))
        close_errors.extend(
            _close_tracked(
                directory_handles,
                "Closing project directories",
                uncertain_handles,
            )
        )
        if close_errors:
            raise RuntimeError(
                f"Handle cleanup is incomplete: {close_errors}; " f"uncertain handles: {len(uncertain_handles)}"
            )
        project_handle = None

        return {
            "success": True,
            "project": project_name,
            "path": project_path,
            "files": ["/".join(parts) for parts, _ in prepared],
        }

    except Exception as original_error:
        if writes_complete:
            # Completed project contents are retained. Never retry NtClose.
            project_handle = None
            raise RuntimeError(
                f"Project contents were written to {project_path}, "
                f"but handle cleanup is incomplete: {original_error}; "
                f"uncertain handles: {len(uncertain_handles)}"
            ) from original_error

        cleanup_errors = []

        for handle in list(reversed(file_handles)):
            delete_error, close_error = _delete_and_close(handle)

            file_handles.remove(handle)
            if close_error is not None:
                uncertain_handles.append(handle)

            if delete_error is not None:
                cleanup_errors.append(f"File deletion failed: {delete_error}")
            if close_error is not None:
                cleanup_errors.append(f"File handle close failed: {close_error}")

        for handle in list(reversed(directory_handles)):
            delete_error, close_error = _delete_and_close(handle)

            directory_handles.remove(handle)
            if close_error is not None:
                uncertain_handles.append(handle)

            if delete_error is not None:
                cleanup_errors.append(f"Directory deletion failed: {delete_error}")
            if close_error is not None:
                cleanup_errors.append(f"Directory handle close failed: {close_error}")

        project_handle = None

        if cleanup_errors:
            raise RuntimeError(
                f"Project creation failed: {original_error}; "
                f"rollback incomplete at {project_path}: {cleanup_errors}"
            ) from original_error
        raise

    finally:
        workspace_close_errors = []

        for handle in reversed(workspace_handles):
            try:
                _close(handle)
            except Exception as cleanup_error:
                uncertain_handles.append(handle)
                workspace_close_errors.append(str(cleanup_error))

        if workspace_close_errors:
            active_error = sys.exc_info()[1]
            message = (
                f"Workspace handle cleanup is incomplete: "
                f"{workspace_close_errors}; "
                f"uncertain handles: {len(uncertain_handles)}"
            )

            if active_error is not None:
                raise RuntimeError(f"{active_error}; {message}") from active_error

            raise RuntimeError(message)
