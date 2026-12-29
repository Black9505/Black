import ctypes
import threading
from ctypes import wintypes
from pathlib import PureWindowsPath


if ctypes.sizeof(ctypes.c_void_p) != 8:
    raise RuntimeError("64-bit Python required")

k = ctypes.WinDLL("kernel32", use_last_error=True)
nt = ctypes.WinDLL("ntdll")

HANDLE = ctypes.c_void_p
NTSTATUS = ctypes.c_long
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


def nt_success(status):
    """NT_SUCCESS with explicit 32-bit NTSTATUS normalization."""
    value = int(status) & 0xFFFFFFFF
    if value & 0x80000000:
        value -= 0x100000000
    return value >= 0

FILE_LIST_DIRECTORY = 0x0001
FILE_READ_ATTRIBUTES = 0x0080
FILE_DELETE = 0x00010000
SYNCHRONIZE = 0x00100000

FILE_SHARE_READ_WRITE = 0x3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000

FILE_OPEN = 1
FILE_DIRECTORY_FILE = 0x1
FILE_NON_DIRECTORY_FILE = 0x40
FILE_SYNCHRONOUS_IO_NONALERT = 0x20
FILE_OPEN_REPARSE_POINT = 0x00200000

FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", wintypes.LPWSTR),
    ]


class OBJECT_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.ULONG),
        ("RootDirectory", HANDLE),
        ("ObjectName", ctypes.POINTER(UNICODE_STRING)),
        ("Attributes", wintypes.ULONG),
        ("SecurityDescriptor", HANDLE),
        ("SecurityQualityOfService", HANDLE),
    ]


class IO_STATUS_BLOCK(ctypes.Structure):
    _fields_ = [
        ("Status", HANDLE),
        ("Information", ctypes.c_size_t),
    ]


class FILE_ATTRIBUTE_TAG_INFO(ctypes.Structure):
    _fields_ = [
        ("FileAttributes", wintypes.DWORD),
        ("ReparseTag", wintypes.DWORD),
    ]


class FILE_STANDARD_INFO(ctypes.Structure):
    _fields_ = [
        ("AllocationSize", ctypes.c_longlong),
        ("EndOfFile", ctypes.c_longlong),
        ("NumberOfLinks", wintypes.DWORD),
        ("DeletePending", wintypes.BOOLEAN),
        ("Directory", wintypes.BOOLEAN),
    ]


class FILE_ID_128(ctypes.Structure):
    _fields_ = [
        ("Identifier", ctypes.c_ubyte * 16),
    ]


class FILE_ID_INFO(ctypes.Structure):
    _fields_ = [
        ("VolumeSerialNumber", ctypes.c_ulonglong),
        ("FileId", FILE_ID_128),
    ]


k.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    HANDLE, wintypes.DWORD, wintypes.DWORD, HANDLE
]
k.CreateFileW.restype = HANDLE

k.GetFileInformationByHandleEx.argtypes = [
    HANDLE, ctypes.c_int, HANDLE, wintypes.DWORD
]
k.GetFileInformationByHandleEx.restype = wintypes.BOOL

k.CloseHandle.argtypes = [HANDLE]
k.CloseHandle.restype = wintypes.BOOL

nt.NtCreateFile.argtypes = [
    ctypes.POINTER(HANDLE), wintypes.ULONG,
    ctypes.POINTER(OBJECT_ATTRIBUTES),
    ctypes.POINTER(IO_STATUS_BLOCK), HANDLE,
    wintypes.ULONG, wintypes.ULONG,
    wintypes.ULONG, wintypes.ULONG,
    HANDLE, wintypes.ULONG
]
nt.NtCreateFile.restype = NTSTATUS


def close_handle(handle):
    if handle is not None and handle.value:
        if not k.CloseHandle(handle):
            raise OSError(
                ctypes.get_last_error(),
                "CloseHandle failed"
            )
        handle.value = None


def nt_open_relative(
    parent,
    name,
    access,
    options,
    handle_sink=None,
    owner=None,
    share_access=None
):
    encoded = name.encode("utf-16-le")
    buffer = ctypes.create_unicode_buffer(name)

    us = UNICODE_STRING(
        len(encoded),
        len(encoded) + 2,
        ctypes.cast(buffer, wintypes.LPWSTR)
    )

    oa = OBJECT_ATTRIBUTES(
        ctypes.sizeof(OBJECT_ATTRIBUTES),
        parent,
        ctypes.pointer(us),
        0x40,
        None,
        None
    )

    iosb = IO_STATUS_BLOCK()
    result = HANDLE()

    status = nt.NtCreateFile(
        ctypes.byref(result),
        access,
        ctypes.byref(oa),
        ctypes.byref(iosb),
        None,
        0,
        (
            FILE_SHARE_READ_WRITE
            if share_access is None
            else share_access
        ),
        FILE_OPEN,
        options | FILE_OPEN_REPARSE_POINT,
        None,
        0
    )

    code = int(status) & 0xFFFFFFFF

    if not nt_success(status):
        cleanup_error = None

        if result.value:
            try:
                close_handle(result)
            except Exception as exc:
                cleanup_error = exc
                if handle_sink is not None:
                    handle_sink.append(result)
                if owner is not None:
                    owner._mark_cleanup_pending(result)

        message = (
            f"NtCreateFile({name}) failed: "
            f"NTSTATUS=0x{code:08X}"
        )

        if cleanup_error is not None:
            raise RuntimeError(
                message + "; returned handle cleanup failed: "
                + repr(cleanup_error)
            ) from cleanup_error

        raise RuntimeError(message)

    if not result.value:
        raise RuntimeError(
            f"NtCreateFile({name}) returned success "
            "without a valid handle"
        )

    return result


def query_tag(handle):
    info = FILE_ATTRIBUTE_TAG_INFO()

    if not k.GetFileInformationByHandleEx(
        handle, 9, ctypes.byref(info), ctypes.sizeof(info)
    ):
        raise OSError(
            ctypes.get_last_error(),
            "FileAttributeTagInfo query failed"
        )

    return info.FileAttributes, info.ReparseTag


def query_standard(handle):
    info = FILE_STANDARD_INFO()

    if not k.GetFileInformationByHandleEx(
        handle, 1, ctypes.byref(info), ctypes.sizeof(info)
    ):
        raise OSError(
            ctypes.get_last_error(),
            "FileStandardInfo query failed"
        )

    return info


def query_file_identity(handle):
    info = FILE_ID_INFO()

    if not k.GetFileInformationByHandleEx(
        handle, 18, ctypes.byref(info), ctypes.sizeof(info)
    ):
        raise OSError(
            ctypes.get_last_error(),
            "FileIdInfo query failed"
        )

    return (
        int(info.VolumeSerialNumber),
        bytes(info.FileId.Identifier)
    )


class GuardedFile:
    def __init__(
        self,
        handle,
        link_count,
        shared_lock,
        owner,
        owned_handles
    ):
        self.handle = handle
        self.link_count = link_count
        self._lock = shared_lock
        self._owner = owner
        self._owned_handles = list(owned_handles)

    def close(self):
        with self._lock:
            self._owner._close_owned_handles_locked(
                self._owned_handles
            )




class NativePathGuardInitializationError(RuntimeError):
    """Initialization failed and native handle cleanup is incomplete."""

    def __init__(self, guard, initialization_error, cleanup_error):
        self.guard = guard
        self.initialization_error = initialization_error
        self.cleanup_error = cleanup_error

        super().__init__(
            "NativePathGuard initialization failed and cleanup is "
            "incomplete; retry cleanup through exception.guard.close()"
        )

class NativePathGuard:
    """
    Experimental Windows path guard.

    Keeps directory handles open without FILE_SHARE_DELETE.
    Opens every child relative to its already pinned parent.
    Rejects reparse points and files with multiple hardlinks.
    """

    def __init__(self, project_root):
        self._handles = []
        self._protective_handles = {}
        self._cleanup_pending_handles = {}
        self._closed = False
        self._cleanup_failed = False
        self._lock = threading.RLock()

        path = PureWindowsPath(str(project_root))

        if not path.is_absolute() or not path.drive:
            raise ValueError("Project root must be an absolute drive path")

        if path.drive.startswith("\\\\"):
            raise ValueError("UNC paths are not supported")

        components = path.parts[1:]

        if any(part in ("", ".", "..") or ":" in part
               for part in components):
            raise ValueError("Unsafe project-root component")

        drive_root = path.drive + "\\"

        raw = k.CreateFileW(
            drive_root,
            FILE_LIST_DIRECTORY | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
            FILE_SHARE_READ_WRITE,
            None,
            3,
            FILE_FLAG_BACKUP_SEMANTICS,
            None
        )

        if raw == INVALID_HANDLE_VALUE:
            raise OSError(
                ctypes.get_last_error(),
                f"Cannot open volume root: {drive_root}"
            )

        root_handle = HANDLE(raw)
        self._handles.append(root_handle)

        try:
            self._validate_directory(root_handle, drive_root)

            current = root_handle

            for component in components:
                child = nt_open_relative(
                    current,
                    component,
                    FILE_LIST_DIRECTORY |
                    FILE_READ_ATTRIBUTES |
                    SYNCHRONIZE,
                    FILE_DIRECTORY_FILE |
                    FILE_SYNCHRONOUS_IO_NONALERT,
                    handle_sink=self._handles,
                    owner=self
                )

                self._handles.append(child)
                self._validate_directory(child, component)
                current = child

            self._root_handle = current

        except Exception as initialization_error:
            try:
                self.close()
            except Exception as cleanup_error:
                raise NativePathGuardInitializationError(
                    self,
                    initialization_error,
                    cleanup_error
                ) from initialization_error

            raise

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError("NativePathGuard is closed")
        if self._cleanup_failed:
            raise RuntimeError(
                "NativePathGuard cleanup is incomplete; retry close()"
            )

    def _mark_cleanup_pending(self, handle):
        if handle is not None and handle.value:
            self._cleanup_pending_handles[id(handle)] = handle
        self._refresh_cleanup_state()

    def _clear_cleanup_pending(self, handle):
        if handle is not None:
            self._cleanup_pending_handles.pop(id(handle), None)
        self._refresh_cleanup_state()

    def _refresh_cleanup_state(self):
        self._cleanup_pending_handles = {
            key: handle
            for key, handle in self._cleanup_pending_handles.items()
            if handle is not None and handle.value
        }
        self._cleanup_failed = bool(self._cleanup_pending_handles)

    def _validate_directory(self, handle, label):
        attrs, tag = query_tag(handle)

        if not (attrs & FILE_ATTRIBUTE_DIRECTORY):
            raise RuntimeError(
                f"Not a directory: {label}, attrs=0x{attrs:08X}"
            )

        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError(
                f"Reparse point rejected: {label}, tag=0x{tag:08X}"
            )

    @staticmethod
    def _split_relative(relative_path):
        if not isinstance(relative_path, str) or not relative_path:
            raise ValueError("Relative path must be a non-empty string")

        if "\x00" in relative_path:
            raise ValueError("NUL in relative path")

        if relative_path.startswith(("/", "\\")):
            raise ValueError("Absolute paths are not allowed")

        if len(relative_path) >= 2 and relative_path[1] == ":":
            raise ValueError("Drive-qualified path is not allowed")

        parts = relative_path.replace("\\", "/").split("/")

        if any(
            part in ("", ".", "..") or ":" in part
            for part in parts
        ):
            raise ValueError("Unsafe relative path component")

        return parts

    def open_file(self, relative_path):
        with self._lock:
            self._ensure_open()
            return self._open_file_locked(relative_path)

    
    def _open_file_locked(self, relative_path):
        self._ensure_open()
        parts = self._split_relative(relative_path)

        previous_ids = {
            id(handle) for handle in self._handles
        }

        owned_handles = []

        try:
            current = self._root_handle

            for component in parts[:-1]:
                child = nt_open_relative(
                    current,
                    component,
                    FILE_LIST_DIRECTORY |
                    FILE_READ_ATTRIBUTES |
                    SYNCHRONIZE,
                    FILE_DIRECTORY_FILE |
                    FILE_SYNCHRONOUS_IO_NONALERT,
                    handle_sink=self._handles,
                    owner=self
                )

                self._handles.append(child)
                owned_handles.append(child)

                self._validate_directory(child, component)
                current = child

            filename = parts[-1]

            # Working handles share DELETE so they can coexist with the
            # guard-owned protective handle and with other working handles.
            file_handle = nt_open_relative(
                current,
                filename,
                FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                FILE_NON_DIRECTORY_FILE |
                FILE_SYNCHRONOUS_IO_NONALERT,
                handle_sink=self._handles,
                owner=self,
                share_access=0x7
            )

            self._handles.append(file_handle)
            owned_handles.append(file_handle)

            attrs, tag = query_tag(file_handle)

            if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                raise RuntimeError(
                    f"File reparse point rejected: {filename}, "
                    f"tag=0x{tag:08X}"
                )

            if attrs & FILE_ATTRIBUTE_DIRECTORY:
                raise RuntimeError(
                    f"Expected a file, got directory: {filename}"
                )

            standard = query_standard(file_handle)
            links = int(standard.NumberOfLinks)

            if links != 1:
                raise RuntimeError(
                    f"Hardlink rejected: {filename}, "
                    f"NumberOfLinks={links}"
                )

            identity = query_file_identity(file_handle)
            protective = self._protective_handles.get(identity)

            if protective is not None and not protective.value:
                self._protective_handles.pop(identity, None)
                protective = None

            if protective is None:
                # Open the protective handle relative to the same pinned
                # parent, then compare file IDs to detect path replacement
                # between the working open and protective open.
                protective = nt_open_relative(
                    current,
                    filename,
                    FILE_DELETE | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                    FILE_NON_DIRECTORY_FILE |
                    FILE_SYNCHRONOUS_IO_NONALERT,
                    handle_sink=self._handles,
                    owner=self,
                    share_access=0x3
                )

                self._handles.append(protective)

                protective_identity = query_file_identity(protective)

                if protective_identity != identity:
                    raise RuntimeError(
                        "File identity changed while acquiring "
                        f"protective handle: {filename}"
                    )

                # Close working handles before protective handles when
                # the guard itself is closed. Protection therefore remains
                # active until the associated working handles are closed.
                self._handles.remove(protective)
                working_index = self._handles.index(file_handle)
                self._handles.insert(working_index, protective)

                self._protective_handles[identity] = protective

            return GuardedFile(
                file_handle,
                links,
                self._lock,
                self,
                owned_handles
            )

        except Exception as operation_error:
            newly_registered = [
                handle
                for handle in self._handles
                if id(handle) not in previous_ids
            ]

            if newly_registered:
                try:
                    self._close_owned_handles_locked(
                        newly_registered
                    )
                except Exception as cleanup_error:
                    self._refresh_cleanup_state()
                    raise RuntimeError(
                        "Path open failed and operation cleanup failed: "
                        f"{cleanup_error!r}"
                    ) from operation_error

            raise


    def close(self):
        with self._lock:
            return self._close_locked()

    
    def _close_owned_handles_locked(self, handles):
        errors = []

        for handle in reversed(handles):
            try:
                close_handle(handle)
            except Exception as exc:
                errors.append(exc)
                break
            else:
                for index in range(len(self._handles) - 1, -1, -1):
                    if self._handles[index] is handle:
                        del self._handles[index]
                        break
                self._clear_cleanup_pending(handle)
                for identity, protective in list(
                    self._protective_handles.items()
                ):
                    if protective is handle:
                        self._protective_handles.pop(identity, None)

        if errors:
            # Parent handles retained behind a failed child are pending too.
            for handle in handles:
                if handle is not None and handle.value:
                    self._mark_cleanup_pending(handle)

            self._refresh_cleanup_state()
            raise RuntimeError(
                "Owned handle cleanup failed; handles retained for retry: "
                + "; ".join(repr(error) for error in errors)
            ) from errors[0]

        self._refresh_cleanup_state()

    def _close_locked(self):
        if self._closed:
            return

        close_order = list(reversed(self._handles))

        for index, handle in enumerate(close_order):
            try:
                close_handle(handle)
            except Exception as exc:
                # Keep the failed handle and every not-yet-closed handle.
                # In particular, never release a protective handle while
                # its corresponding working handle may still be open.
                remaining_handles = close_order[index:]

                for pending_handle in remaining_handles:
                    if (
                        pending_handle is not None
                        and pending_handle.value
                    ):
                        self._mark_cleanup_pending(pending_handle)

                self._handles = list(reversed(remaining_handles))
                self._refresh_cleanup_state()

                raise RuntimeError(
                    "Handle cleanup failed; handles retained for retry: "
                    + str(exc)
                ) from exc

            else:
                self._clear_cleanup_pending(handle)

                for identity, protective in list(
                    self._protective_handles.items()
                ):
                    if protective is handle:
                        self._protective_handles.pop(identity, None)

        self._handles = []
        self._refresh_cleanup_state()
        self._protective_handles.clear()
        self._closed = True

    def __enter__(self):
        with self._lock:
            self._ensure_open()
            return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


if __name__ == "__main__":
    import os
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    base = Path(tempfile.mkdtemp(prefix="black_native_guard_"))
    workspace = base / "workspace"
    external = base / "external"
    junction = workspace / "redirect"

    workspace.mkdir()
    external.mkdir()

    normal_file = workspace / "normal.txt"
    normal_file.write_bytes(b"NORMAL_FILE")

    (external / "marker.txt").write_bytes(b"EXTERNAL_MARKER")

    hardlink_source = workspace / "hardlink_source.txt"
    hardlink_source.write_bytes(b"HARDLINK_SOURCE")

    hardlink = workspace / "hardlink.txt"
    os.link(hardlink_source, hardlink)

    junction_created = False
    guard = None
    ordinary = None

    try:
        result = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J",
             str(junction), str(external)],
            capture_output=True,
            text=True
        )

        if result.returncode != 0 or not junction.is_dir():
            raise RuntimeError(
                "Junction creation failed: "
                + (result.stdout or "")
                + (result.stderr or "")
            )

        junction_created = True
        print("TEST_JUNCTION_CREATED: PASS")

        guard = NativePathGuard(workspace)
        print("PROJECT_ROOT_CHAIN_PINNED: PASS")

        ordinary = guard.open_file("normal.txt")

        if ordinary.link_count != 1:
            raise RuntimeError("Unexpected ordinary-file link count")

        print("ORDINARY_FILE_OPEN: PASS")
        print("ORDINARY_FILE_SINGLE_LINK: PASS")

        try:
            guard.open_file("hardlink.txt")
        except RuntimeError as exc:
            if "Hardlink rejected" not in str(exc):
                raise
            print("HARDLINK_REJECTION: PASS")
        else:
            raise RuntimeError("Hardlink was not rejected")

        try:
            guard.open_file("redirect/marker.txt")
        except RuntimeError as exc:
            if "Reparse point rejected" not in str(exc):
                raise
            print("INTERMEDIATE_JUNCTION_REJECTION: PASS")
        else:
            raise RuntimeError("Intermediate junction was not rejected")

        if (external / "marker.txt").read_bytes() != b"EXTERNAL_MARKER":
            raise RuntimeError("External marker was modified")

        print("EXTERNAL_TARGET_UNTOUCHED: PASS")
        print("NATIVE_PATH_GUARD_TESTS: PASS")

    finally:
        if ordinary is not None:
            ordinary.close()

        if guard is not None:
            guard.close()

        if junction_created and junction.exists():
            os.rmdir(junction)

        shutil.rmtree(base, ignore_errors=False)
        print("TEMPORARY_TEST_DATA_CLEANED: PASS")