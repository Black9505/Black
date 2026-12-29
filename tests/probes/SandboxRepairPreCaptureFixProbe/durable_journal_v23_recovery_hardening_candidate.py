from __future__ import annotations
import copy

import ctypes
import hashlib
from ctypes import wintypes
import msvcrt
import threading
from contextlib import contextmanager
import json
import os
import re
import stat
import time
import uuid
from pathlib import Path
from typing import Any


class JournalError(RuntimeError):
    pass



_NATIVE_KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)

_NATIVE_GENERIC_READ = 0x80000000
_NATIVE_GENERIC_WRITE = 0x40000000
_NATIVE_FILE_SHARE_READ = 0x00000001
_NATIVE_FILE_SHARE_WRITE = 0x00000002
_NATIVE_FILE_SHARE_DELETE = 0x00000004
_NATIVE_FILE_READ_ATTRIBUTES = 0x00000080
_NATIVE_OPEN_EXISTING = 3
_NATIVE_OPEN_ALWAYS = 4
_NATIVE_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_NATIVE_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_NATIVE_FILE_ATTRIBUTE_DIRECTORY = 0x00000010
_NATIVE_FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
_NATIVE_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

# Maximum serialized journal manifest size: 16 MiB.
_MAX_MANIFEST_BYTES = 16 * 1024 * 1024


class _NativeFileTime(ctypes.Structure):
    _fields_ = [
        ("low", wintypes.DWORD),
        ("high", wintypes.DWORD),
    ]


class _NativeByHandleFileInformation(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("creation", _NativeFileTime),
        ("access", _NativeFileTime),
        ("write", _NativeFileTime),
        ("volume", wintypes.DWORD),
        ("size_high", wintypes.DWORD),
        ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD),
        ("index_high", wintypes.DWORD),
        ("index_low", wintypes.DWORD),
    ]


_NATIVE_KERNEL32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_NATIVE_KERNEL32.CreateFileW.restype = wintypes.HANDLE

_NATIVE_KERNEL32.GetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(_NativeByHandleFileInformation),
]
_NATIVE_KERNEL32.GetFileInformationByHandle.restype = wintypes.BOOL

_NATIVE_KERNEL32.CloseHandle.argtypes = [wintypes.HANDLE]
_NATIVE_KERNEL32.CloseHandle.restype = wintypes.BOOL


_NATIVE_KERNEL32.ReadFile.argtypes = [
    wintypes.HANDLE,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID,
]
_NATIVE_KERNEL32.ReadFile.restype = wintypes.BOOL


def _open_native_transaction_lock_fd(path: Path) -> int:
    path = Path(path)

    handle = _NATIVE_KERNEL32.CreateFileW(
        str(path),
        _NATIVE_GENERIC_READ | _NATIVE_GENERIC_WRITE,
        _NATIVE_FILE_SHARE_READ | _NATIVE_FILE_SHARE_WRITE,
        None,
        _NATIVE_OPEN_ALWAYS,
        (
            _NATIVE_FILE_FLAG_OPEN_REPARSE_POINT
            | _NATIVE_FILE_FLAG_BACKUP_SEMANTICS
        ),
        None,
    )

    if handle == _NATIVE_INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        raise JournalError(
            f"Could not open native transaction lock: {ctypes.WinError(error)}"
        )

    transferred = False

    try:
        info = _NativeByHandleFileInformation()

        if not _NATIVE_KERNEL32.GetFileInformationByHandle(
            handle,
            ctypes.byref(info),
        ):
            error = ctypes.get_last_error()
            raise JournalError(
                "Could not inspect native transaction lock: "
                f"{ctypes.WinError(error)}"
            )

        attributes = int(info.attributes)

        link_count = int(info.links)

        if link_count != 1:
            raise JournalError(
                f"Hard-linked transaction lock is not allowed: {path} "
                f"({link_count} links)"
            )

        if attributes & _NATIVE_FILE_ATTRIBUTE_REPARSE_POINT:
            raise JournalError(
                f"Reparse point is not allowed for transaction lock: {path}"
            )

        if attributes & _NATIVE_FILE_ATTRIBUTE_DIRECTORY:
            raise JournalError(
                f"Transaction lock path is a directory: {path}"
            )

        try:
            fd = msvcrt.open_osfhandle(
                int(handle),
                os.O_RDWR | getattr(os, "O_BINARY", 0),
            )
        except OSError as exc:
            raise JournalError(
                "Could not convert native transaction lock handle"
            ) from exc

        transferred = True
        return fd

    finally:
        if not transferred:
            _NATIVE_KERNEL32.CloseHandle(handle)


def _reject_reparse_chain(path: Path) -> None:
    """
    Inspect every existing lexical path component without following
    the final component when it is a reparse point.

    Missing tail components are allowed. Existing intermediate
    components must be directories.

    This is path-chain screening, not a race-free filesystem sandbox.
    """
    absolute = Path(os.path.abspath(os.fspath(path)))
    parts = absolute.parts

    if not parts:
        raise JournalError("Empty filesystem path")

    current = Path(parts[0])

    for index, part in enumerate(parts):
        if index:
            current = current / part

        must_be_directory = index < len(parts) - 1

        handle = _NATIVE_KERNEL32.CreateFileW(
            str(current),
            _NATIVE_FILE_READ_ATTRIBUTES,
            (
                _NATIVE_FILE_SHARE_READ
                | _NATIVE_FILE_SHARE_WRITE
                | _NATIVE_FILE_SHARE_DELETE
            ),
            None,
            _NATIVE_OPEN_EXISTING,
            (
                _NATIVE_FILE_FLAG_OPEN_REPARSE_POINT
                | _NATIVE_FILE_FLAG_BACKUP_SEMANTICS
            ),
            None,
        )

        if handle == _NATIVE_INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()

            # A missing component means the remaining tail cannot
            # currently contain an existing reparse point.
            if error in (2, 3):
                return

            raise JournalError(
                f"Could not inspect path component {current}: "
                f"{ctypes.WinError(error)}"
            )

        try:
            info = _NativeByHandleFileInformation()

            if not _NATIVE_KERNEL32.GetFileInformationByHandle(
                handle,
                ctypes.byref(info),
            ):
                error = ctypes.get_last_error()
                raise JournalError(
                    f"Could not inspect path component {current}: "
                    f"{ctypes.WinError(error)}"
                )

            attributes = int(info.attributes)

            if attributes & _NATIVE_FILE_ATTRIBUTE_REPARSE_POINT:
                raise JournalError(
                    f"Reparse point is not allowed: {current}"
                )

            is_directory = bool(
                attributes & _NATIVE_FILE_ATTRIBUTE_DIRECTORY
            )

            if must_be_directory and not is_directory:
                raise JournalError(
                    f"Intermediate path component is not a directory: "
                    f"{current}"
                )

        finally:
            _NATIVE_KERNEL32.CloseHandle(handle)


@contextmanager
def _native_exclusive_transaction_lock(path: Path):
    fd = _open_native_transaction_lock_fd(path)
    locked = False
    operation_error = None

    try:
        try:
            os.lseek(fd, 0, os.SEEK_SET)

            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                locked = True
            except OSError as exc:
                raise JournalError(
                    "Could not acquire native transaction lock"
                ) from exc

            # Initialize only after exclusive lock acquisition.
            if os.fstat(fd).st_size == 0:
                os.lseek(fd, 0, os.SEEK_SET)
                written = os.write(fd, b"\0")

                if written != 1:
                    raise JournalError(
                        "Could not initialize transaction lock byte"
                    )

                os.fsync(fd)

            os.lseek(fd, 0, os.SEEK_SET)
            yield fd

        except BaseException as exc:
            operation_error = exc

    finally:
        cleanup_errors = []

        try:
            if locked:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except BaseException as exc:
            cleanup_errors.append(exc)

        try:
            os.close(fd)
        except BaseException as exc:
            cleanup_errors.append(exc)

        all_errors = []

        if operation_error is not None:
            all_errors.append(operation_error)

        all_errors.extend(cleanup_errors)

        if len(all_errors) == 1:
            error = all_errors[0]
            raise error.with_traceback(error.__traceback__)

        if all_errors:
            raise BaseExceptionGroup(
                "Transaction operation and cleanup failed",
                all_errors,
            )





def _read_native_regular_file(path: Path) -> bytes:
    """
    Read a regular, single-link file through one native Windows HANDLE.

    The handle is opened without write/delete sharing. Link count,
    reparse status and directory status are checked on that same handle.
    """
    path = Path(path)

    handle = _NATIVE_KERNEL32.CreateFileW(
        str(path),
        _NATIVE_GENERIC_READ,
        _NATIVE_FILE_SHARE_READ,
        None,
        _NATIVE_OPEN_EXISTING,
        (
            _NATIVE_FILE_FLAG_OPEN_REPARSE_POINT
            | _NATIVE_FILE_FLAG_BACKUP_SEMANTICS
        ),
        None,
    )

    if handle == _NATIVE_INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        raise JournalError(
            f"Could not open native manifest file: {ctypes.WinError(error)}"
        )

    try:
        info = _NativeByHandleFileInformation()

        if not _NATIVE_KERNEL32.GetFileInformationByHandle(
            handle,
            ctypes.byref(info),
        ):
            error = ctypes.get_last_error()
            raise JournalError(
                "Could not inspect native manifest file: "
                f"{ctypes.WinError(error)}"
            )

        attributes = int(info.attributes)
        link_count = int(info.links)

        if attributes & _NATIVE_FILE_ATTRIBUTE_REPARSE_POINT:
            raise JournalError(
                f"Manifest reparse point is not allowed: {path}"
            )

        if attributes & _NATIVE_FILE_ATTRIBUTE_DIRECTORY:
            raise JournalError(
                f"Manifest path is a directory: {path}"
            )

        if link_count != 1:
            raise JournalError(
                f"Hard-linked manifest is not allowed: {path} "
                f"({link_count} links)"
            )

        expected_size = (
            (int(info.size_high) << 32) | int(info.size_low)
        )

        if expected_size > _MAX_MANIFEST_BYTES:
            raise JournalError(
                f"Manifest exceeds maximum size of "
                f"{_MAX_MANIFEST_BYTES} bytes: {path} "
                f"({expected_size} bytes)"
            )

        chunks = []
        total_read = 0

        while True:
            buffer = ctypes.create_string_buffer(65536)
            bytes_read = wintypes.DWORD(0)

            if not _NATIVE_KERNEL32.ReadFile(
                handle,
                buffer,
                len(buffer),
                ctypes.byref(bytes_read),
                None,
            ):
                error = ctypes.get_last_error()
                raise JournalError(
                    f"Could not read native manifest file: "
                    f"{ctypes.WinError(error)}"
                )

            count = int(bytes_read.value)

            if count == 0:
                break

            total_read += count

            if total_read > _MAX_MANIFEST_BYTES:
                raise JournalError(
                    f"Manifest exceeded maximum size while reading: "
                    f"{path}"
                )

            if total_read > expected_size:
                raise JournalError(
                    f"Manifest size changed while reading: {path}"
                )

            chunks.append(buffer.raw[:count])

        if total_read != expected_size:
            raise JournalError(
                f"Manifest size mismatch while reading: {path}; "
                f"expected {expected_size}, read {total_read}"
            )

        return b"".join(chunks)

    finally:
        _NATIVE_KERNEL32.CloseHandle(handle)


class JournalStore:
    VERSION = 1
    STATES = {
        "PREPARED",
        "APPLYING",
        "COMMITTED",
        "ROLLBACK_REQUIRED",
        "MANUAL_RECOVERY",
        "ROLLED_BACK",
    }
    TERMINAL = {"COMMITTED", "ROLLED_BACK"}
    _thread_locks: dict[str, threading.Lock] = {}
    _thread_locks_guard = threading.Lock()
    TRANSITIONS = {
        "PREPARED": {"APPLYING", "ROLLBACK_REQUIRED", "MANUAL_RECOVERY"},
        "APPLYING": {"COMMITTED", "ROLLBACK_REQUIRED", "MANUAL_RECOVERY"},
        "ROLLBACK_REQUIRED": {"MANUAL_RECOVERY"},
        "MANUAL_RECOVERY": set(),
        "COMMITTED": set(),
        "ROLLED_BACK": set(),
    }

    def __init__(self, root: str | Path, transaction_id: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", transaction_id):
            raise JournalError("Invalid transaction_id")

        self.root = Path(root).absolute()
        self.transaction_id = transaction_id
        self.directory = self.root / transaction_id
        self.manifest_path = self.directory / "manifest.json"

    @contextmanager
    def _exclusive_transaction_lock(self):
        # Persistent lock file: never unlink it after releasing the lock.
        self._reject_reparse(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._reject_reparse(self.root)

        lock_path = self.root / f".{self.transaction_id}.lock"
        self._reject_reparse(lock_path)

        key = os.path.normcase(str(lock_path))
        with self._thread_locks_guard:
            thread_lock = self._thread_locks.setdefault(
                key, threading.Lock()
            )

        # Python lock serializes threads; native lock coordinates processes.
        with thread_lock:
            with _native_exclusive_transaction_lock(lock_path):
                yield

    @staticmethod
    def _reject_reparse(path: Path) -> None:
        _reject_reparse_chain(path)

    @staticmethod
    def _canonical(value: dict[str, Any]) -> bytes:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")

    @classmethod
    def _seal(cls, payload: dict[str, Any]) -> dict[str, Any]:
        result = dict(payload)
        result["checksum"] = hashlib.sha256(cls._canonical(payload)).hexdigest()
        return result

    @classmethod
    def _validate_entries(
        cls,
        entries: Any,
    ) -> list[dict[str, Any]]:
        if not isinstance(entries, list):
            raise JournalError("entries must be a list")

        seen_paths: set[str] = set()
        reserved_names = {
            "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
            "COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³",
        }

        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise JournalError(f"Entry {index} must be an object")

            if set(entry) != {"path", "before", "after"}:
                raise JournalError(
                    f"Entry {index} fields do not match schema"
                )

            raw_path = entry["path"]
            before = entry["before"]
            after = entry["after"]

            if not isinstance(raw_path, str) or not raw_path:
                raise JournalError(
                    f"Entry {index} path must be a non-empty string"
                )

            if not isinstance(before, str):
                raise JournalError(f"Entry {index} before must be a string")

            if not isinstance(after, str):
                raise JournalError(f"Entry {index} after must be a string")

            if any(ord(char) < 32 or ord(char) == 127 for char in raw_path):
                raise JournalError(
                    f"Entry {index} path contains control characters"
                )

            normalized = raw_path.replace(chr(92), "/")

            if normalized.startswith("/") or ":" in normalized:
                raise JournalError(f"Entry {index} path must be relative")

            components = normalized.split("/")

            if any(part in ("", ".", "..") for part in components):
                raise JournalError(
                    f"Entry {index} path contains an invalid component"
                )

            for component in components:
                if component.endswith((" ", ".")):
                    raise JournalError(
                        f"Entry {index} path has a trailing space or dot"
                    )

                if any(char in '<>:"|?*' for char in component):
                    raise JournalError(
                        f"Entry {index} path contains an invalid Windows character"
                    )

                stem = component.split(".", 1)[0].upper()
                if stem in reserved_names:
                    raise JournalError(
                        f"Entry {index} path uses a reserved Windows name"
                    )

            path_key = "/".join(components).casefold()
            if path_key in seen_paths:
                raise JournalError(
                    f"Entry {index} duplicates another target path"
                )
            seen_paths.add(path_key)

        return entries

    @classmethod
    def _validate(cls, document: Any, expected_id: str) -> dict[str, Any]:
        if not isinstance(document, dict):
            raise JournalError("Manifest must be an object")

        required = {
            "version", "transaction_id", "state",
            "created_ns", "updated_ns", "entries",
            "metadata", "checksum",
        }
        if set(document) != required:
            raise JournalError("Manifest fields do not match schema")

        if type(document["version"]) is not int:
            raise JournalError("Invalid manifest version type")
        if document["version"] != cls.VERSION:
            raise JournalError("Unsupported manifest version")

        if not isinstance(document["transaction_id"], str):
            raise JournalError("Invalid transaction ID type")
        if document["transaction_id"] != expected_id:
            raise JournalError("Transaction ID mismatch")

        if not isinstance(document["state"], str):
            raise JournalError("Invalid transaction state type")
        if document["state"] not in cls.STATES:
            raise JournalError("Invalid transaction state")

        cls._validate_entries(document["entries"])
        if not isinstance(document["metadata"], dict):
            raise JournalError("metadata must be an object")

        if type(document["created_ns"]) is not int:
            raise JournalError("Invalid created_ns")
        if type(document["updated_ns"]) is not int:
            raise JournalError("Invalid updated_ns")
        if not isinstance(document["checksum"], str):
            raise JournalError("Invalid checksum type")

        supplied = document["checksum"]
        payload = {k: v for k, v in document.items() if k != "checksum"}
        expected = hashlib.sha256(cls._canonical(payload)).hexdigest()
        if not isinstance(supplied, str) or supplied != expected:
            raise JournalError("Manifest checksum mismatch")

        return document

    def _prepare_directory(self) -> None:
        self._reject_reparse(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._reject_reparse(self.root)

        if not self.directory.exists():
            self.directory.mkdir()
        self._reject_reparse(self.directory)

        if not self.directory.is_dir():
            raise JournalError("Transaction path is not a directory")

    def _atomic_write(self, document: dict[str, Any]) -> None:
        self._reject_reparse(self.directory)
        self._reject_reparse(self.manifest_path)

        data = self._canonical(document)

        if len(data) > _MAX_MANIFEST_BYTES:
            raise JournalError(
                f"Serialized manifest exceeds maximum size of "
                f"{_MAX_MANIFEST_BYTES} bytes "
                f"({len(data)} bytes)"
            )

        temp_path = self.directory / f".manifest-{uuid.uuid4().hex}.tmp"

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(temp_path, flags, 0o600)
        try:
            with os.fdopen(fd, "wb", closefd=True) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temp_path, self.manifest_path)

            # Read-back verification after replacement.
            readback = _read_native_regular_file(self.manifest_path)
            if readback != data:
                raise JournalError("Manifest read-back mismatch")

            parsed = json.loads(readback.decode("utf-8"))
            self._validate(parsed, self.transaction_id)
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def create(
        self,
        entries: list[dict[str, Any]],
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        entries_snapshot = copy.deepcopy(entries)
        metadata_snapshot = (
            {} if metadata is None else copy.deepcopy(metadata)
        )

        self._validate_entries(entries_snapshot)
        if not isinstance(metadata_snapshot, dict):
            raise JournalError("metadata must be an object")

        with self._exclusive_transaction_lock():
            self._reject_reparse(self.directory)
            if self.directory.exists():
                raise JournalError("Transaction directory already exists")

            self._prepare_directory()
            now = time.time_ns()
            payload = {
                "version": self.VERSION,
                "transaction_id": self.transaction_id,
                "state": "PREPARED",
                "created_ns": now,
                "updated_ns": now,
                "entries": entries_snapshot,
                "metadata": metadata_snapshot,
            }
            document = self._seal(payload)
            self._atomic_write(document)
            return document

    def load(self) -> dict[str, Any]:
        self._reject_reparse(self.root)
        self._reject_reparse(self.directory)
        self._reject_reparse(self.manifest_path)

        raw = _read_native_regular_file(self.manifest_path)
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise JournalError("Manifest is unreadable JSON") from exc

        return self._validate(document, self.transaction_id)

    def update(
        self,
        state: str,
        entries: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(state, str) or state not in self.STATES:
            raise JournalError("Invalid target state")

        with self._exclusive_transaction_lock():
            # Read the current manifest only after acquiring the lock.
            current = self.load()
            old_state = current["state"]

            if state not in self.TRANSITIONS[old_state]:
                raise JournalError(
                    f"Illegal transition: {old_state} -> {state}"
                )

            new_entries = copy.deepcopy(
                current["entries"] if entries is None else entries
            )
            new_metadata = copy.deepcopy(
                current["metadata"] if metadata is None else metadata
            )

            self._validate_entries(new_entries)
            if not isinstance(new_metadata, dict):
                raise JournalError("metadata must be an object")

            payload = {
                key: current[key]
                for key in ("version", "transaction_id", "created_ns")
            }
            payload.update({
                "state": state,
                "updated_ns": time.time_ns(),
                "entries": new_entries,
                "metadata": new_metadata,
            })

            document = self._seal(payload)
            self._atomic_write(document)
            return document

    @classmethod
    def discover(cls, root: str | Path) -> list[dict[str, Any]]:
        base = Path(root).absolute()
        if not base.exists():
            return []

        cls._reject_reparse(base)
        found = []

        for directory in sorted(base.iterdir()):
            if not directory.is_dir():
                continue
            cls._reject_reparse(directory)

            manifest = directory / "manifest.json"
            if not manifest.exists():
                continue

            store = cls(base, directory.name)
            document = store.load()
            if document["state"] not in cls.TERMINAL:
                found.append(document)

        return found
