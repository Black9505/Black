from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile

from pathlib import Path, PurePosixPath
from typing import Callable



import ctypes
from ctypes import wintypes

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

            kernel32.SetEndOfFile.argtypes = [wintypes.HANDLE]
            kernel32.SetEndOfFile.restype = wintypes.BOOL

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


class OwnedReplaceHandle(OwnedCreateHandle):
    """Exclusive retained handle for in-place replace and rollback."""

    OPEN_EXISTING = 3

    def __init__(self, target):
        self.path = Path(target)
        self.handle = None

        raw = self._api().CreateFileW(
            str(self.path),
            self.GENERIC_READ | self.GENERIC_WRITE,
            0,
            None,
            self.OPEN_EXISTING,
            self.FILE_ATTRIBUTE_NORMAL,
            None,
        )

        if raw is None:
            error = ctypes.get_last_error() or 1
            raise OSError(
                error,
                f"CreateFileW(OPEN_EXISTING) failed: "
                f"{ctypes.FormatError(error)}",
            )

        value = int(raw) if isinstance(raw, int) else raw.value
        if value is None or value == self.INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error() or 1
            raise OSError(
                error,
                f"CreateFileW(OPEN_EXISTING) failed: "
                f"{ctypes.FormatError(error)}",
            )

        self.handle = value

    def write_all(self, data):
        handle = self._require_handle()
        api = self._api()

        self._check(
            api.SetFilePointerEx(handle, 0, None, self.FILE_BEGIN),
            "SetFilePointerEx",
        )

        view = memoryview(data)
        offset = 0

        while offset < len(view):
            chunk = bytes(view[offset:offset + 65536])
            buffer = ctypes.create_string_buffer(chunk)
            written = wintypes.DWORD()

            self._check(
                api.WriteFile(
                    handle,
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

        self._check(
            api.SetEndOfFile(handle),
            "SetEndOfFile",
        )


SE_FILE_OBJECT = 1
OWNER_SECURITY_INFORMATION = 0x00000001
GROUP_SECURITY_INFORMATION = 0x00000002
DACL_SECURITY_INFORMATION = 0x00000004
PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
UNPROTECTED_DACL_SECURITY_INFORMATION = 0x20000000
SE_DACL_PROTECTED = 0x1000

_WIN32_API = None


def _load_win32_api():
    """Load Win32 security APIs only when ACL copying is requested."""
    global _WIN32_API

    if os.name != "nt":
        raise OSError("Windows security APIs are unavailable on this platform")

    if _WIN32_API is None:
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        get_named = advapi.GetNamedSecurityInfoW
        get_named.argtypes = [
            wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        get_named.restype = wintypes.DWORD

        set_named = advapi.SetNamedSecurityInfoW
        set_named.argtypes = [
            wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
        ]
        set_named.restype = wintypes.DWORD

        get_control = advapi.GetSecurityDescriptorControl
        get_control.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.WORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        get_control.restype = wintypes.BOOL

        local_free = kernel32.LocalFree
        local_free.argtypes = [ctypes.c_void_p]
        local_free.restype = ctypes.c_void_p

        _WIN32_API = (get_named, set_named, get_control, local_free)

    return _WIN32_API




def copy_owner_group_dacl(source, destination):
    (
        GetNamedSecurityInfoW,
        SetNamedSecurityInfoW,
        GetSecurityDescriptorControl,
        LocalFree,
    ) = _load_win32_api()

    owner = ctypes.c_void_p()
    group = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    sacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()

    primary_error = None

    try:
        result = GetNamedSecurityInfoW(
            str(source), SE_FILE_OBJECT,
            OWNER_SECURITY_INFORMATION |
            GROUP_SECURITY_INFORMATION |
            DACL_SECURITY_INFORMATION,
            ctypes.byref(owner), ctypes.byref(group),
            ctypes.byref(dacl), ctypes.byref(sacl),
            ctypes.byref(descriptor),
        )

        if result != 0:
            raise OSError(result, "GetNamedSecurityInfoW failed")

        control = wintypes.WORD()
        revision = wintypes.DWORD()

        if not GetSecurityDescriptorControl(
            descriptor, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        flags = (
            OWNER_SECURITY_INFORMATION |
            GROUP_SECURITY_INFORMATION |
            DACL_SECURITY_INFORMATION
        )

        if control.value & SE_DACL_PROTECTED:
            flags |= PROTECTED_DACL_SECURITY_INFORMATION
        else:
            flags |= UNPROTECTED_DACL_SECURITY_INFORMATION

        result = SetNamedSecurityInfoW(
            str(destination), SE_FILE_OBJECT, flags,
            owner, group, dacl, None
        )

        if result != 0:
            raise OSError(result, "SetNamedSecurityInfoW failed")

    except BaseException as exc:
        primary_error = exc
        raise
    finally:
        if descriptor:
            cleanup_error = None

            try:
                free_result = LocalFree(descriptor)

                if free_result:
                    message = (
                        "LocalFree failed: returned non-NULL pointer "
                        f"0x{int(free_result):X}"
                    )
                    cleanup_error = OSError(message)

            except Exception as exc:
                cleanup_error = exc

            if cleanup_error is not None:
                if primary_error is not None:
                    primary_error.add_note(
                        "Secondary cleanup failure in LocalFree: "
                        f"{cleanup_error!r}"
                    )
                else:
                    raise cleanup_error



class PatchValidationError(ValueError):
    """Patch rejected before any project files are changed."""


class PatchApplyError(RuntimeError):
    """Patch application failed or rollback was incomplete."""


class AtomicReplaceCommittedError(OSError):
    """The replacement committed, although os.replace reported an error."""

    def __init__(
        self,
        message: str,
        committed_identity: tuple[int, int],
        original_exception: BaseException | None = None,
    ):
        super().__init__(message)
        self.committed_identity = committed_identity
        self.original_exception = original_exception


class RepairPatch:
    VERSION = 1
    MAX_FILES = 20
    MAX_FILE_SIZE = 100_000
    MAX_TOTAL_SIZE = 500_000
    MAX_PATH_LENGTH = 240

    BLOCKED_PARTS = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "build",
        "dist",
        "backups",
    }

    BLOCKED_SUFFIXES = {
        ".exe", ".dll", ".pyd", ".so", ".bin", ".dat",
        ".db", ".sqlite", ".sqlite3", ".ico",
        ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".zip", ".7z", ".rar", ".pdf",
        ".docx", ".xlsx", ".pptx",
    }

    RESERVED_NAMES = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    HASH_RE = re.compile(r"^[0-9a-f]{64}$")

    def __init__(self, workspace_root, recovery_root=None):
        raw = Path(os.path.abspath(os.fspath(workspace_root)))

        self._assert_no_links(raw)

        if not raw.is_dir():
            raise PatchValidationError(
                "Workspace directory does not exist"
            )

        self.workspace_root = raw.resolve()

        if recovery_root is None:
            recovery_raw = self.workspace_root.parent / (
                f".{self.workspace_root.name}_repair_recovery"
            )
        else:
            recovery_raw = Path(
                os.path.abspath(os.fspath(recovery_root))
            )

        self._assert_no_links(recovery_raw)

        if (
            recovery_raw == self.workspace_root
            or recovery_raw in self.workspace_root.parents
            or self.workspace_root in recovery_raw.parents
        ):
            raise PatchValidationError(
                "Recovery root must be outside the workspace root"
            )

        if recovery_raw.exists() and not recovery_raw.is_dir():
            raise PatchValidationError(
                "Recovery root exists but is not a directory"
            )

        self.recovery_root = recovery_raw.resolve(strict=False)

    def _discard_recovery_artifacts(
        self,
        prepared,
        transaction_dir=None,
    ):
        errors = []

        for item in prepared:
            owned = item.get("recovery_handle")

            if owned is None:
                continue

            try:
                owned.mark_delete()
            except BaseException as exc:
                errors.append(
                    f"{item['relative']}: recovery delete marking failed: "
                    f"{type(exc).__name__}: {exc}"
                )

            try:
                owned.close()
            except BaseException as exc:
                errors.append(
                    f"{item['relative']}: recovery handle close failed: "
                    f"{type(exc).__name__}: {exc}"
                )

        if transaction_dir is not None:
            try:
                transaction_dir.rmdir()
            except FileNotFoundError:
                pass
            except BaseException as exc:
                errors.append(
                    f"recovery transaction directory cleanup failed: "
                    f"{type(exc).__name__}: {exc}"
                )

        return errors

    def _close_recovery_handles(self, prepared):
        errors = []

        for item in prepared:
            owned = item.get("recovery_handle")

            if owned is None:
                continue

            try:
                owned.close()
            except BaseException as exc:
                errors.append(
                    f"{item['relative']}: recovery handle close failed: "
                    f"{type(exc).__name__}: {exc}"
                )

        return errors

    def _create_recovery_artifacts(self, prepared):
        replace_items = [
            item for item in prepared
            if item["action"] == "replace"
        ]

        if not replace_items:
            return None

        recovery_root = self.recovery_root
        parent = recovery_root.parent

        if not parent.is_dir():
            raise PatchApplyError(
                "Recovery root parent directory does not exist: "
                f"{parent}"
            )

        self._assert_no_links(parent)
        self._assert_no_links(recovery_root)

        if recovery_root.exists():
            if not recovery_root.is_dir():
                raise PatchApplyError(
                    "Recovery root is not a directory"
                )
        else:
            try:
                recovery_root.mkdir()
            except FileExistsError:
                if (
                    not recovery_root.is_dir()
                    or recovery_root.is_symlink()
                ):
                    raise PatchApplyError(
                        "Recovery root appeared as an unsafe filesystem object"
                    )

        self._assert_no_links(recovery_root)

        transaction_dir = Path(
            tempfile.mkdtemp(
                prefix="transaction_",
                dir=str(recovery_root),
            )
        )

        self._assert_no_links(transaction_dir)

        try:
            for index, item in enumerate(replace_items):
                recovery_path = transaction_dir / (
                    f"{index:04d}_original.bin"
                )

                self._assert_no_links(recovery_path.parent)

                owned = OwnedCreateHandle(recovery_path)

                item["recovery_handle"] = owned
                item["recovery_path"] = recovery_path

                original = item["original"]
                expected_hash = hashlib.sha256(original).hexdigest()

                owned.write_all(original)
                owned.flush()

                saved = owned.read_all()
                native_identity = owned.identity()
                path_identity = self._file_identity(recovery_path)

                native_file_index = (
                    (native_identity[1] << 32) | native_identity[2]
                )

                if (
                    saved != original
                    or len(saved) != len(original)
                    or hashlib.sha256(saved).hexdigest() != expected_hash
                    or native_file_index != path_identity[1]
                ):
                    raise PatchApplyError(
                        "Recovery artifact verification failed: "
                        f"{item['relative']}"
                    )

                item["recovery_identity"] = native_identity
                item["recovery_path_identity"] = path_identity
                item["recovery_size"] = len(saved)
                item["recovery_sha256"] = expected_hash

            return transaction_dir

        except BaseException as primary_error:
            cleanup_errors = self._discard_recovery_artifacts(
                prepared,
                transaction_dir,
            )

            if cleanup_errors and hasattr(primary_error, "add_note"):
                primary_error.add_note(
                    "Recovery artifact cleanup was incomplete: "
                    + " | ".join(cleanup_errors)
                )

            raise

    @staticmethod
    def _is_link(path: Path) -> bool:
        try:
            if path.is_symlink():
                return True

            checker = getattr(path, "is_junction", None)

            if callable(checker) and checker():
                return True

        except OSError as exc:
            raise PatchValidationError(
                f"Cannot safely inspect path: {path}"
            ) from exc

        return False

    @classmethod
    def _assert_no_links(cls, path: Path) -> None:
        """
        Check every existing component before resolving the path.
        This detects symlinks and junctions in existing ancestors.
        """
        path = Path(os.path.abspath(os.fspath(path)))

        current = Path(path.anchor)

        for part in path.parts[1:]:
            current = current / part

            if cls._is_link(current):
                raise PatchValidationError(
                    f"Symlink or junction is not allowed: {current}"
                )

    def _get_project_root(self, project_root) -> Path:
        raw = Path(os.path.abspath(os.fspath(project_root)))

        self._assert_no_links(raw)

        if not raw.is_dir():
            raise PatchValidationError(
                "Selected project directory does not exist"
            )

        root = raw.resolve()

        if root.parent != self.workspace_root:
            raise PatchValidationError(
                "Only direct child projects are allowed"
            )

        self._assert_no_links(root)

        return root

    @classmethod
    def _validate_relative_path(cls, value: str) -> PurePosixPath:
        if not isinstance(value, str) or not value:
            raise PatchValidationError("Empty or invalid file path")

        if len(value) > cls.MAX_PATH_LENGTH:
            raise PatchValidationError("File path is too long")

        if "\x00" in value or "\\" in value or ":" in value:
            raise PatchValidationError("Invalid path characters")

        if any(ord(char) < 32 for char in value):
            raise PatchValidationError("Control characters in path")

        relative = PurePosixPath(value)

        if relative.is_absolute():
            raise PatchValidationError("Absolute paths are forbidden")

        parts = relative.parts

        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise PatchValidationError("Invalid relative path")

        for part in parts:
            if part.rstrip(" .") != part:
                raise PatchValidationError(
                    "Trailing spaces or dots are forbidden"
                )

            if part.casefold() in cls.BLOCKED_PARTS:
                raise PatchValidationError(
                    f"Protected directory is forbidden: {part}"
                )

            if part.split(".")[0].upper() in cls.RESERVED_NAMES:
                raise PatchValidationError(
                    f"Reserved Windows filename: {part}"
                )

        suffix = Path(parts[-1]).suffix.lower()

        if suffix in cls.BLOCKED_SUFFIXES:
            raise PatchValidationError(
                f"Protected file type is forbidden: {suffix}"
            )

        return relative

    def _safe_target(
        self,
        root: Path,
        relative: PurePosixPath,
    ) -> Path:
        current = root

        for index, part in enumerate(relative.parts):
            current = current / part

            if self._is_link(current):
                raise PatchValidationError(
                    f"Symlink or junction in target path: {current}"
                )

            exists = current.exists()

            if exists and index < len(relative.parts) - 1:
                if not current.is_dir():
                    raise PatchValidationError(
                        f"Parent component is not a directory: {current}"
                    )

        target = current.resolve(strict=False)

        if not target.is_relative_to(root):
            raise PatchValidationError(
                "Target escapes the selected project"
            )

        return target

    @staticmethod
    def _file_hash(path: Path) -> str:
        digest = hashlib.sha256()

        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)

        return digest.hexdigest()

    @staticmethod
    def _file_identity(path: Path) -> tuple[int, int]:
        info = path.stat()
        return info.st_dev, info.st_ino

    @staticmethod
    def _file_snapshot(path: Path) -> tuple[bytes, tuple[int, int]]:
        """
        Read bytes and identity from the same open file handle.
        Verify that the path still identifies that file after reading.
        """
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())

            if not stat.S_ISREG(before.st_mode):
                raise PatchValidationError(
                    f"Target is not a regular file: {path}"
                )

            data = stream.read()
            after = os.fstat(stream.fileno())

        identity = (before.st_dev, before.st_ino)
        after_identity = (after.st_dev, after.st_ino)

        try:
            path_identity = RepairPatch._file_identity(path)
        except OSError as exc:
            raise PatchValidationError(
                f"Cannot verify file identity: {path}"
            ) from exc

        if after_identity != identity or path_identity != identity:
            raise PatchValidationError(
                f"File identity changed while reading: {path}"
            )

        return data, identity

    @staticmethod
    def _write_all(stream, data: bytes) -> None:
        """Write all bytes or fail instead of accepting a short write."""
        view = memoryview(data)
        offset = 0

        while offset < len(view):
            remaining = len(view) - offset
            written = stream.write(view[offset:])

            if (
                type(written) is not int
                or written <= 0
                or written > remaining
            ):
                raise OSError(
                    f"File write made invalid progress: {written!r}"
                )

            offset += written

    @staticmethod
    def _atomic_replace(target: Path, data: bytes) -> tuple[int, int]:
        """
        Write and verify a temporary file, preserve its ACL, then replace
        the destination. Detect a replacement that committed before an
        exception was reported by os.replace.
        """
        temporary = None
        primary_error = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".black_repair_",
                suffix=".tmp",
                dir=str(target.parent),
                delete=False,
            ) as stream:
                temporary = Path(stream.name)

                RepairPatch._write_all(stream, data)
                stream.flush()
                os.fsync(stream.fileno())

            temporary_data, identity = RepairPatch._file_snapshot(temporary)

            if temporary_data != data:
                raise OSError(
                    "Temporary file content verification failed"
                )

            copy_owner_group_dacl(target, temporary)

            if RepairPatch._file_identity(temporary) != identity:
                raise OSError(
                    "Temporary file identity changed during ACL copy"
                )

            try:
                os.replace(temporary, target)
            except BaseException as replace_error:
                try:
                    committed_data, committed_identity = (
                        RepairPatch._file_snapshot(target)
                    )
                except BaseException as verification_error:
                    # The prepared temporary file identity is only a
                    # candidate. apply() must verify the actual target
                    # identity and content before attempting rollback.
                    verification_error._black_repair_identity_candidate = (
                        identity
                    )
                    verification_error._black_repair_sha256_candidate = (
                        hashlib.sha256(data).hexdigest()
                    )

                    replace_error.add_note(
                        "Could not verify target after os.replace error: "
                        f"{verification_error!r}. "
                        "Prepared identity was attached for guarded "
                        "rollback verification."
                    )
                    raise

                if (
                    committed_identity == identity
                    and committed_data == data
                ):
                    raise AtomicReplaceCommittedError(
                        "Replacement committed despite os.replace error",
                        identity,
                        original_exception=replace_error,
                    ) from replace_error

                replace_error.add_note(
                    "Target does not match the prepared temporary file; "
                    "commit was not confirmed"
                )
                raise

            temporary = None
            return identity

        except BaseException as exc:
            primary_error = exc
            raise

        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except BaseException as cleanup_error:
                    cleanup_note = (
                        "Secondary temporary-file cleanup failure "
                        f"for {temporary}: {cleanup_error!r}"
                    )

                    if primary_error is None:
                        raise

                    primary_interruption = primary_error

                    if isinstance(
                        primary_error, AtomicReplaceCommittedError
                    ):
                        primary_interruption = (
                            primary_error.original_exception
                        )

                    primary_is_interruption = (
                        isinstance(primary_interruption, BaseException)
                        and not isinstance(primary_interruption, Exception)
                    )

                    if not isinstance(cleanup_error, Exception):
                        if primary_is_interruption:
                            if hasattr(primary_interruption, "add_note"):
                                primary_interruption.add_note(cleanup_note)
                        else:
                            if hasattr(cleanup_error, "add_note"):
                                cleanup_error.add_note(
                                    "Primary operation also failed: "
                                    f"{primary_error!r}"
                                )
                            raise cleanup_error from primary_error
                    else:
                        if hasattr(primary_error, "add_note"):
                            primary_error.add_note(cleanup_note)

    @staticmethod
    def _create_exclusive(target: Path, data: bytes, on_created):
        """
        Create a new file with CREATE_NEW and retain its exclusive
        native handle until commit or rollback has finished.
        """
        owned = OwnedCreateHandle(target)
        registered = False

        try:
            # Register the exclusive handle before identity inspection.
            # If identity() fails, rollback must still know that this
            # transaction created a file and owns its open handle.
            on_created(None, owned)
            registered = True

            identity = owned.identity()

            # Publish the verified identity before the first write.
            on_created(identity, owned)

            owned.write_all(data)
            owned.flush()

            return identity

        except BaseException as primary_error:
            if not registered:
                try:
                    owned.close()
                except BaseException as close_error:
                    if hasattr(primary_error, "add_note"):
                        primary_error.add_note(
                            "Secondary failure closing unregistered "
                            f"created-file handle: {close_error!r}"
                        )
            raise

    @staticmethod
    def _make_parent_directories(target: Path, root: Path, created: list):
        missing = []
        current = target.parent

        while current != root and not current.exists():
            missing.append(current)
            current = current.parent

        if current != root and not current.is_relative_to(root):
            raise PatchValidationError(
                "Parent directory escapes project"
            )

        for directory in reversed(missing):
            RepairPatch._assert_no_links(directory)

            directory.mkdir()

            created.append(directory)

            RepairPatch._assert_no_links(directory)

    def _validate_patch(self, root: Path, patch: dict):
        if not isinstance(patch, dict):
            raise PatchValidationError("Patch must be a JSON object")

        if set(patch) != {"version", "project", "changes"}:
            raise PatchValidationError("Unexpected patch structure")

        if type(patch["version"]) is not int or patch["version"] != self.VERSION:
            raise PatchValidationError("Unsupported patch version")

        if patch["project"] != root.name:
            raise PatchValidationError(
                "Patch project does not match selected project"
            )

        changes = patch["changes"]

        if not isinstance(changes, list) or not changes:
            raise PatchValidationError("Patch contains no changes")

        if len(changes) > self.MAX_FILES:
            raise PatchValidationError("Too many files in patch")

        prepared = []
        seen = set()
        total_size = 0

        for change in changes:
            if not isinstance(change, dict):
                raise PatchValidationError("Invalid change entry")

            if set(change) != {
                "path",
                "action",
                "expected_sha256",
                "content",
            }:
                raise PatchValidationError(
                    "Unexpected change entry structure"
                )

            relative = self._validate_relative_path(change["path"])
            key = str(relative).casefold()

            if key in seen:
                raise PatchValidationError(
                    f"Duplicate target path: {relative}"
                )

            seen.add(key)

            action = change["action"]

            if action not in {"create", "replace"}:
                raise PatchValidationError(
                    "Only create and replace actions are allowed"
                )

            content = change["content"]

            if not isinstance(content, str):
                raise PatchValidationError(
                    "File content must be UTF-8 text"
                )

            if "\x00" in content:
                raise PatchValidationError(
                    "Binary or NUL-containing content is forbidden"
                )

            try:
                data = content.encode("utf-8", errors="strict")
            except UnicodeEncodeError as exc:
                raise PatchValidationError(
                    "Content cannot be encoded as UTF-8"
                ) from exc

            if len(data) > self.MAX_FILE_SIZE:
                raise PatchValidationError(
                    f"File is too large: {relative}"
                )

            total_size += len(data)

            if total_size > self.MAX_TOTAL_SIZE:
                raise PatchValidationError(
                    "Patch total size limit exceeded"
                )

            expected = change["expected_sha256"]

            if action == "create":
                if expected is not None:
                    raise PatchValidationError(
                        "Create action must have null expected_sha256"
                    )
            else:
                if (
                    not isinstance(expected, str)
                    or not self.HASH_RE.fullmatch(expected)
                ):
                    raise PatchValidationError(
                        "Replace action requires a valid SHA-256"
                    )

            target = self._safe_target(root, relative)

            if action == "create":
                if target.exists():
                    raise PatchValidationError(
                        f"Create target already exists: {relative}"
                    )
                original = None

            else:
                if not target.exists() or not target.is_file():
                    raise PatchValidationError(
                        f"Replace target is not a regular file: {relative}"
                    )

                original, original_identity = self._file_snapshot(target)

                if len(original) > self.MAX_FILE_SIZE:
                    raise PatchValidationError(
                        f"Original file is too large: {relative}"
                    )

                actual = hashlib.sha256(original).hexdigest()

                if actual != expected:
                    raise PatchValidationError(
                        f"SHA-256 mismatch: {relative}"
                    )

                try:
                    original.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise PatchValidationError(
                        f"Original file is not valid UTF-8 text: {relative}"
                    ) from exc

            prepared.append({
                "relative": str(relative),
                "target": target,
                "action": action,
                "data": data,
                "original": original,
                "expected": expected,
                "new_hash": hashlib.sha256(data).hexdigest(),
                "original_identity": (
                    original_identity if action == "replace" else None
                ),
                "applied_identity": None,
                "created_identity": None,
                "created_handle": None,
                "created_complete": False,
                "replace_handle": None,
                "replace_handle_identity": None,
            })

        return prepared

    def apply(
        self,
        project_root,
        patch: dict,
        backup_callback: Callable,
        expected_identities: dict | None = None,
        ) -> dict:
        """
        Apply a validated patch.

        backup_callback(relative_path, target_path, original_bytes)
        is called for every changed file before any write.
        For newly created files, original_bytes is None.
        """
        if not callable(backup_callback):
            raise PatchValidationError(
                "A backup callback is required"
            )

        root = self._get_project_root(project_root)
        prepared = self._validate_patch(root, patch)

        if expected_identities is not None:
            if not isinstance(expected_identities, dict):
                raise PatchValidationError(
                    "Expected identities must be a dictionary"
                )

            replace_paths = {
                item["relative"]
                for item in prepared
                if item["action"] == "replace"
            }

            if set(expected_identities) != replace_paths:
                raise PatchValidationError(
                    "Expected identity paths do not match replace targets"
                )

            for relative, identity in expected_identities.items():
                if (
                    not isinstance(identity, (tuple, list))
                    or len(identity) != 2
                    or any(type(value) is not int for value in identity)
                ):
                    raise PatchValidationError(
                        f"Invalid expected file identity: {relative}"
                    )

                item = next(
                    entry for entry in prepared
                    if entry["relative"] == relative
                )

                if tuple(identity) != item["original_identity"]:
                    raise PatchValidationError(
                        f"Expected file identity mismatch: {relative}"
                    )

        # Recheck all targets before backup.
        for item in prepared:
            target = self._safe_target(
                root,
                PurePosixPath(item["relative"]),
            )

            if item["action"] == "create":
                if target.exists():
                    raise PatchValidationError(
                        f"Create target appeared: {item['relative']}"
                    )
            else:
                if (
                    not target.is_file()
                    or self._file_identity(target) != item["original_identity"]
                    or self._file_hash(target) != item["expected"]
                ):
                    raise PatchValidationError(
                        f"Target changed before backup: {item['relative']}"
                    )

        # Acquire and verify every replacement handle before backups.
        # No pathname-based fallback is permitted.
        recovery_transaction_dir = None

        try:
            for item in prepared:
                if item["action"] != "replace":
                    continue

                target = item["target"]
                self._assert_no_links(target)

                owned = OwnedReplaceHandle(target)
                item["replace_handle"] = owned

                native_identity = owned.identity()
                path_identity = self._file_identity(target)
                native_file_index = (
                    (native_identity[1] << 32) | native_identity[2]
                )

                if (
                    path_identity != item["original_identity"]
                    or native_file_index != item["original_identity"][1]
                ):
                    raise PatchApplyError(
                        "Exclusive handle identity mismatch: "
                        f"{item['relative']}"
                    )

                locked_data = owned.read_all()
                if (
                    locked_data != item["original"]
                    or hashlib.sha256(locked_data).hexdigest()
                    != item["expected"]
                ):
                    raise PatchApplyError(
                        "Target content changed under exclusive handle: "
                        f"{item['relative']}"
                    )

                item["replace_handle_identity"] = native_identity

            # Preserve verified originals before callbacks or project writes.
            recovery_transaction_dir = self._create_recovery_artifacts(
                prepared
            )

            # All backups still complete before the first project write.
            for item in prepared:
                backup_callback(
                    item["relative"],
                    item["target"],
                    item["original"],
                )

        except BaseException as primary_error:
            close_errors = []
            close_interruptions = []

            recovery_cleanup_errors = self._discard_recovery_artifacts(
                prepared,
                recovery_transaction_dir,
            )

            close_errors.extend(
                f"recovery cleanup: {error}"
                for error in recovery_cleanup_errors
            )

            for entry in prepared:
                owned = entry.get("replace_handle")
                if owned is None:
                    continue
                try:
                    owned.close()
                except BaseException as close_error:
                    close_errors.append(
                        f"{entry['relative']}: "
                        f"{type(close_error).__name__}: {close_error}"
                    )
                    if not isinstance(close_error, Exception):
                        close_interruptions.append(close_error)

            if close_interruptions:
                interruption = close_interruptions[0]
                if hasattr(interruption, "add_note"):
                    interruption.add_note(
                        "Preflight/backup cleanup failures: "
                        + " | ".join(close_errors)
                    )
                raise interruption from primary_error

            if close_errors:
                raise PatchApplyError(
                    "Preflight/backup failed and handle cleanup was incomplete: "
                    + " | ".join(close_errors)
                ) from primary_error

            raise

        applied = []
        created_directories = []

        try:
            for item in prepared:
                relative = PurePosixPath(item["relative"])

                target = self._safe_target(root, relative)

                if target != item["target"]:
                    raise PatchApplyError(
                        f"Target path changed: {item['relative']}"
                    )

                self._make_parent_directories(
                    target,
                    root,
                    created_directories,
                )

                # Recheck immediately before the write.
                self._assert_no_links(target.parent)

                if item["action"] == "create":
                    if target.exists():
                        raise PatchApplyError(
                            f"Create target appeared: {item['relative']}"
                        )

                    # O_EXCL prevents replacing a file created by another
                    # process between the existence check and file creation.
                    def register_created(identity, owned):
                        item["created_identity"] = identity
                        item["created_handle"] = owned

                        # The first call registers ownership before identity
                        # inspection. The second call supplies the verified
                        # identity without adding the item twice.
                        if not item.get("_created_registered", False):
                            item["_created_registered"] = True
                            applied.append(item)

                    self._create_exclusive(
                        target,
                        item["data"],
                        register_created,
                    )
                    item["created_complete"] = True

                else:
                    self._assert_no_links(target)
                    owned = item.get("replace_handle")

                    if owned is None:
                        raise PatchApplyError(
                            "Exclusive replace handle unavailable; "
                            "refusing pathname-based replacement"
                        )

                    if owned.identity() != item["replace_handle_identity"]:
                        raise PatchApplyError(
                            "Replace handle identity changed: "
                            f"{item['relative']}"
                        )

                    if self._file_identity(target) != item["original_identity"]:
                        raise PatchApplyError(
                            "Replacement path identity changed: "
                            f"{item['relative']}"
                        )

                    current_data = owned.read_all()
                    if (
                        current_data != item["original"]
                        or hashlib.sha256(current_data).hexdigest()
                        != item["expected"]
                    ):
                        raise PatchApplyError(
                            "Replacement content changed under exclusive "
                            f"handle: {item['relative']}"
                        )

                    # Register before writing: a partial write must enter rollback.
                    applied.append(item)
                    owned.write_all(item["data"])
                    owned.flush()

                    committed_data = owned.read_all()
                    if (
                        committed_data != item["data"]
                        or hashlib.sha256(committed_data).hexdigest()
                        != item["new_hash"]
                        or owned.identity() != item["replace_handle_identity"]
                        or self._file_identity(target)
                        != item["original_identity"]
                    ):
                        raise PatchApplyError(
                            "In-place replacement verification failed: "
                            f"{item['relative']}"
                        )

        except BaseException as original_error:
            rollback_errors = []
            rollback_interruptions = []

            for item in reversed(applied):
                target = item["target"]

                try:
                    if item["action"] == "create":
                        owned = item.get("created_handle")

                        if owned is None:
                            raise PatchApplyError(
                                "Owned create handle is unavailable; "
                                "refusing path-based deletion"
                            )

                        create_rollback_error = None

                        try:
                            current_identity = owned.identity()

                            if current_identity != item["created_identity"]:
                                raise PatchApplyError(
                                    "Created file handle identity changed; "
                                    "refusing to delete it"
                                )

                            if not item["created_complete"]:
                                raise PatchApplyError(
                                    "Created file was not fully committed; "
                                    "partial content was preserved"
                                )

                            current_data = owned.read_all()
                            current_hash = hashlib.sha256(
                                current_data
                            ).hexdigest()

                            if current_hash != item["new_hash"]:
                                raise PatchApplyError(
                                    "Created file content changed; "
                                    "refusing to delete it"
                                )

                            owned.mark_delete()

                        except BaseException as create_error:
                            create_rollback_error = create_error

                        try:
                            owned.close()
                        except BaseException as close_error:
                            rollback_errors.append(
                                f"{item['relative']}: handle close failed: "
                                f"{type(close_error).__name__}: {close_error}"
                            )
                            if not isinstance(close_error, Exception):
                                rollback_interruptions.append(close_error)

                        if create_rollback_error is not None:
                            raise create_rollback_error

                    else:
                        self._assert_no_links(target)
                        owned = item.get("replace_handle")

                        if owned is None:
                            raise PatchApplyError(
                                "Exclusive replace handle unavailable during "
                                "rollback; refusing pathname-based recovery"
                            )

                        if owned.identity() != item["replace_handle_identity"]:
                            raise PatchApplyError(
                                "Replace handle identity changed during rollback"
                            )

                        if self._file_identity(target) != item["original_identity"]:
                            raise PatchApplyError(
                                "Replacement path identity changed during "
                                "rollback; refusing unsafe recovery"
                            )

                        current_data = owned.read_all()

                        if current_data == item["original"]:
                            continue

                        # Restore through the same exclusive handle, including
                        # after a partial write.
                        owned.write_all(item["original"])
                        owned.flush()

                        restored_data = owned.read_all()
                        if (
                            restored_data != item["original"]
                            or owned.identity() != item["replace_handle_identity"]
                            or self._file_identity(target)
                            != item["original_identity"]
                        ):
                            raise PatchApplyError(
                                "In-place rollback verification failed"
                            )

                except BaseException as rollback_error:
                    rollback_errors.append(
                        f"{item['relative']}: "
                        f"{type(rollback_error).__name__}: {rollback_error}"
                    )

                    if not isinstance(rollback_error, Exception):
                        rollback_interruptions.append(rollback_error)

            for item in prepared:
                owned = item.get("replace_handle")
                if owned is None:
                    continue
                try:
                    owned.close()
                except BaseException as close_error:
                    rollback_errors.append(
                        f"{item['relative']}: replace handle close failed: "
                        f"{type(close_error).__name__}: {close_error}"
                    )
                    if not isinstance(close_error, Exception):
                        rollback_interruptions.append(close_error)

            for directory in reversed(created_directories):
                try:
                    directory.rmdir()
                except FileNotFoundError:
                    pass
                except OSError as cleanup_error:
                    rollback_errors.append(
                        f"directory {directory}: "
                        f"{type(cleanup_error).__name__}: {cleanup_error}"
                    )
                except BaseException as cleanup_error:
                    rollback_errors.append(
                        f"directory {directory}: "
                        f"{type(cleanup_error).__name__}: {cleanup_error}"
                    )

                    if not isinstance(cleanup_error, Exception):
                        rollback_interruptions.append(cleanup_error)

            recovery_cleanup_errors = []

            if rollback_errors:
                # An incomplete rollback requires manual recovery.
                # Close handles but do not mark recovery files for deletion.
                recovery_close_errors = self._close_recovery_handles(
                    prepared
                )

                rollback_errors.extend(recovery_close_errors)

            else:
                # All project originals were restored and verified.
                # Recovery copies are no longer needed.
                recovery_cleanup_errors = self._discard_recovery_artifacts(
                    prepared,
                    recovery_transaction_dir,
                )

            if recovery_cleanup_errors and hasattr(original_error, "add_note"):
                original_error.add_note(
                    "Rollback completed, but recovery artifact cleanup "
                    "was incomplete: "
                    + " | ".join(recovery_cleanup_errors)
                )

            original_interruption = original_error

            if isinstance(original_error, AtomicReplaceCommittedError):
                original_interruption = original_error.original_exception

            original_is_interruption = (
                isinstance(original_interruption, BaseException)
                and not isinstance(original_interruption, Exception)
            )

            # Preserve the original cancellation if rollback also failed.
            if original_is_interruption and rollback_errors:
                details = (
                    "CRITICAL: rollback was incomplete. "
                    + " | ".join(rollback_errors)
                )

                if hasattr(original_interruption, "add_note"):
                    original_interruption.add_note(details)

                if original_interruption is original_error:
                    raise original_interruption

                raise original_interruption from original_error

            # If the original failure was ordinary, preserve an interruption
            # that occurred while attempting rollback.
            if rollback_interruptions:
                interruption = rollback_interruptions[0]
                details = (
                    "CRITICAL: rollback was incomplete. "
                    + " | ".join(rollback_errors)
                )

                if hasattr(interruption, "add_note"):
                    interruption.add_note(details)

                    if len(rollback_interruptions) > 1:
                        interruption.add_note(
                            "Additional rollback interruptions: "
                            + "; ".join(
                                f"{type(exc).__name__}: {exc}"
                                for exc in rollback_interruptions[1:]
                            )
                        )

                raise interruption from original_error

            if rollback_errors:
                raise PatchApplyError(
                    "CRITICAL: rollback was incomplete. "
                    + " | ".join(rollback_errors)
                ) from original_error

            # Preserve cancellation semantics after a successful rollback.
            # AtomicReplaceCommittedError carries the original exception
            # when os.replace committed before reporting an interruption.
            interruption = original_error

            if isinstance(original_error, AtomicReplaceCommittedError):
                interruption = original_error.original_exception

            if isinstance(interruption, BaseException) and not isinstance(
                interruption, Exception
            ):
                raise interruption

            raise PatchApplyError(
                f"Patch failed; rollback completed: {original_error}"
            ) from original_error

        # The transaction is committed. Close errors must never trigger rollback.
        close_errors = []
        close_interruptions = []

        for item in prepared:
            for handle_key in ("created_handle", "replace_handle"):
                owned = item.get(handle_key)
                if owned is None:
                    continue

                try:
                    owned.close()
                except BaseException as close_error:
                    close_errors.append(
                        f"{item['relative']} ({handle_key}): "
                        f"{type(close_error).__name__}: {close_error}"
                    )
                    if not isinstance(close_error, Exception):
                        close_interruptions.append(close_error)

        recovery_cleanup_errors = []

        if close_errors:
            # Commit already happened. Preserve recovery copies for manual
            # intervention if project handle cleanup was incomplete.
            recovery_close_errors = self._close_recovery_handles(
                prepared
            )

            close_errors.extend(recovery_close_errors)

        else:
            # Commit and project handle closure succeeded.
            recovery_cleanup_errors = self._discard_recovery_artifacts(
                prepared,
                recovery_transaction_dir,
            )

        if close_interruptions:
            interruption = close_interruptions[0]
            details = (
                "Patch was committed; no rollback was attempted. "
                "One or more owned handles could not be closed. "
                + " | ".join(close_errors)
            )
            if hasattr(interruption, "add_note"):
                interruption.add_note(details)
            raise interruption

        if close_errors:
            error = PatchApplyError(
                "Patch committed, but one or more owned handles "
                "could not be closed; no rollback was attempted: "
                + " | ".join(close_errors)
            )
            error.committed = True
            raise error

        return {
            "success": True,
            "project": root.name,
            "files_changed": len(applied),
            "changed_paths": [
                item["relative"] for item in applied
            ],
            "recovery_cleanup_errors": recovery_cleanup_errors,
        }
