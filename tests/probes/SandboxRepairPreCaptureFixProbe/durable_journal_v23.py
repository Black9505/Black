from __future__ import annotations

import hashlib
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
        "ROLLBACK_REQUIRED": {"ROLLED_BACK", "MANUAL_RECOVERY"},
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
        # The lock file is persistent. Do not unlink it after releasing
        # the lock: other processes may already have it open.
        self.root.mkdir(parents=True, exist_ok=True)
        self._reject_reparse(self.root)

        lock_path = self.root / f".{self.transaction_id}.lock"
        self._reject_reparse(lock_path)

        key = os.path.normcase(str(lock_path))
        with self._thread_locks_guard:
            thread_lock = self._thread_locks.setdefault(
                key, threading.Lock()
            )

        with thread_lock:
            flags = os.O_RDWR | os.O_CREAT
            flags |= getattr(os, "O_BINARY", 0)
            fd = os.open(lock_path, flags, 0o600)

            try:
                self._reject_reparse(lock_path)

                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\\0")
                    os.fsync(fd)

                os.lseek(fd, 0, os.SEEK_SET)

                try:
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                except OSError as exc:
                    raise JournalError(
                        "Could not acquire transaction lock"
                    ) from exc

                try:
                    yield
                finally:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(fd)


    @staticmethod
    def _reject_reparse(path: Path) -> None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return

        attrs = getattr(info, "st_file_attributes", 0)
        reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if stat.S_ISLNK(info.st_mode) or (attrs & reparse):
            raise JournalError(f"Reparse point is not allowed: {path}")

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

        if not isinstance(document["entries"], list):
            raise JournalError("entries must be a list")
        if not all(isinstance(item, dict) for item in document["entries"]):
            raise JournalError("Every entry must be an object")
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
            readback = self.manifest_path.read_bytes()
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
        if not isinstance(entries, list) or not all(
            isinstance(item, dict) for item in entries
        ):
            raise JournalError("entries must be a list of objects")
        if metadata is not None and not isinstance(metadata, dict):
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
                "entries": entries,
                "metadata": metadata or {},
            }
            document = self._seal(payload)
            self._atomic_write(document)
            return document

    def load(self) -> dict[str, Any]:
        self._reject_reparse(self.root)
        self._reject_reparse(self.directory)
        self._reject_reparse(self.manifest_path)

        raw = self.manifest_path.read_bytes()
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

            new_entries = current["entries"] if entries is None else entries
            new_metadata = (
                current["metadata"] if metadata is None else metadata
            )

            if not isinstance(new_entries, list) or not all(
                isinstance(item, dict) for item in new_entries
            ):
                raise JournalError("entries must be a list of objects")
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
