from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid

from datetime import datetime
from pathlib import Path, PurePosixPath


class JournalError(RuntimeError):
    pass


class TransactionJournal:
    FORMAT = 1

    STATUSES = {
        "PREPARED",
        "APPLYING",
        "PATCH_APPLIED",
        "COMMITTED",
        "ROLLED_BACK",
        "RECOVERY_REQUIRED",
        "CONFLICT",
        "RECOVERED",
    }

    TOP_KEYS = {
        "format",
        "transaction_id",
        "project",
        "session_name",
        "status",
        "created_at",
        "updated_at",
        "changes",
    }

    CHANGE_KEYS = {
        "path",
        "action",
        "original_exists",
        "original_sha256",
        "new_sha256",
        "backup_file",
    }

    HASH_RE = re.compile(r"^[0-9a-f]{64}$")
    ID_RE = re.compile(r"^[0-9a-f]{32}$")
    PROJECT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

    def __init__(self, backup_root):
        self.backup_root = Path(backup_root).resolve(strict=True)
        self._reject_link(self.backup_root)

        if not self.backup_root.is_dir():
            raise JournalError("Backup root is not a directory")

        self.root = self.backup_root / ".transactions"

        if os.path.lexists(self.root):
            self._reject_link(self.root)
            if not self.root.is_dir():
                raise JournalError("Transaction root is not a directory")
        else:
            self.root.mkdir()

        self._reject_link(self.root)
        if self.root.resolve(strict=True).parent != self.backup_root:
            raise JournalError("Transaction root escaped backup root")

    @staticmethod
    def _reject_link(path):
        path = Path(path)
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise JournalError(f"Link or junction is forbidden: {path}")

    @staticmethod
    def _unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise JournalError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    @staticmethod
    def _timestamp():
        return datetime.now().astimezone().isoformat()

    def validate(self, document):
        if not isinstance(document, dict) or set(document) != self.TOP_KEYS:
            raise JournalError("Invalid transaction document structure")

        if type(document["format"]) is not int or document["format"] != 1:
            raise JournalError("Unsupported transaction format")

        transaction_id = document["transaction_id"]
        if not isinstance(transaction_id, str) or not self.ID_RE.fullmatch(transaction_id):
            raise JournalError("Invalid transaction id")

        project = document["project"]
        if not isinstance(project, str) or not self.PROJECT_RE.fullmatch(project):
            raise JournalError("Invalid project name")

        session = document["session_name"]
        if (
            not isinstance(session, str)
            or not session.startswith(f"AUTO_REPAIR_{project}_")
            or "/" in session
            or "\\" in session
            or session in {".", ".."}
        ):
            raise JournalError("Invalid backup session name")

        if document["status"] not in self.STATUSES:
            raise JournalError("Invalid transaction status")

        for key in ("created_at", "updated_at"):
            value = document[key]
            if not isinstance(value, str):
                raise JournalError(f"Invalid {key}")
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise JournalError(f"{key} must include timezone")

        changes = document["changes"]
        if not isinstance(changes, list) or not 1 <= len(changes) <= 20:
            raise JournalError("Invalid transaction change count")

        seen = set()

        for entry in changes:
            if not isinstance(entry, dict) or set(entry) != self.CHANGE_KEYS:
                raise JournalError("Invalid transaction change structure")

            relative = entry["path"]
            if not isinstance(relative, str) or not relative or "\\" in relative:
                raise JournalError("Invalid relative path")

            path = PurePosixPath(relative)
            if path.is_absolute() or str(path) != relative:
                raise JournalError("Non-canonical relative path")
            if any(part in {"", ".", ".."} for part in path.parts):
                raise JournalError("Unsafe relative path")
            if ":" in relative:
                raise JournalError("Drive-qualified path is forbidden")

            key = relative.casefold()
            if key in seen:
                raise JournalError("Duplicate transaction path")
            seen.add(key)

            action = entry["action"]
            exists = entry["original_exists"]

            if action not in {"create", "replace"}:
                raise JournalError("Invalid action")
            if type(exists) is not bool:
                raise JournalError("Invalid original_exists")

            if action == "replace" and exists is not True:
                raise JournalError("Replace must have an original file")
            if action == "create" and exists is not False:
                raise JournalError("Create must not have an original file")

            original_hash = entry["original_sha256"]
            new_hash = entry["new_sha256"]
            backup_file = entry["backup_file"]

            if not isinstance(new_hash, str) or not self.HASH_RE.fullmatch(new_hash):
                raise JournalError("Invalid new SHA-256")

            if action == "replace":
                if not isinstance(original_hash, str) or not self.HASH_RE.fullmatch(original_hash):
                    raise JournalError("Invalid original SHA-256")
                if not isinstance(backup_file, str) or not re.fullmatch(r"[0-9]{3}\.bin", backup_file):
                    raise JournalError("Invalid backup filename")
            else:
                if original_hash is not None or backup_file is not None:
                    raise JournalError("Create entry must not have original backup")

        return True

    def _path_for(self, transaction_id):
        if not isinstance(transaction_id, str) or not self.ID_RE.fullmatch(transaction_id):
            raise JournalError("Invalid transaction id")
        return self.root / f"{transaction_id}.json"

    def write(self, document):
        self.validate(document)

        destination = self._path_for(document["transaction_id"])
        self._reject_link(destination)

        temporary = self.root / (
            f".{document['transaction_id']}.{uuid.uuid4().hex}.tmp"
        )
        self._reject_link(temporary)

        payload = json.dumps(
            document,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ).encode("utf-8")

        try:
            with open(temporary, "xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())

            self._reject_link(temporary)
            self._reject_link(destination)
            os.replace(temporary, destination)

        except Exception:
            try:
                if os.path.lexists(temporary) and not temporary.is_symlink():
                    temporary.unlink()
            except OSError:
                pass
            raise

        return destination

    def load(self, transaction_id):
        source = self._path_for(transaction_id)
        self._reject_link(source)

        if not source.is_file():
            raise JournalError("Transaction journal is missing")

        raw = source.read_bytes()
        if len(raw) > 1024 * 1024:
            raise JournalError("Transaction journal is too large")

        document = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=self._unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(
                JournalError(f"Invalid JSON constant: {value}")
            ),
        )

        self.validate(document)

        if document["transaction_id"] != transaction_id:
            raise JournalError("Transaction id mismatch")

        return document


def make_test_document():
    now = TransactionJournal._timestamp()
    transaction_id = uuid.uuid4().hex

    original = b"original contents"
    updated = b"updated contents"

    return {
        "format": 1,
        "transaction_id": transaction_id,
        "project": "PROJECT_A",
        "session_name": "AUTO_REPAIR_PROJECT_A_TEST",
        "status": "PREPARED",
        "created_at": now,
        "updated_at": now,
        "changes": [
            {
                "path": "one.txt",
                "action": "replace",
                "original_exists": True,
                "original_sha256": hashlib.sha256(original).hexdigest(),
                "new_sha256": hashlib.sha256(updated).hexdigest(),
                "backup_file": "001.bin",
            },
            {
                "path": "two.txt",
                "action": "create",
                "original_exists": False,
                "original_sha256": None,
                "new_sha256": hashlib.sha256(b"created").hexdigest(),
                "backup_file": None,
            },
        ],
    }


def run_tests():
    with tempfile.TemporaryDirectory(prefix="BLACK_AI_TXN_JOURNAL_") as temp:
        backup_root = Path(temp)
        journal = TransactionJournal(backup_root)
        document = make_test_document()
        transaction_id = document["transaction_id"]

        first_path = journal.write(document)
        assert first_path.is_file()

        loaded = journal.load(transaction_id)
        assert loaded["status"] == "PREPARED"
        assert len(loaded["changes"]) == 2
        print("JOURNAL_CREATE_AND_READ: PASS")

        loaded["status"] = "APPLYING"
        loaded["updated_at"] = TransactionJournal._timestamp()
        journal.write(loaded)

        reopened = journal.load(transaction_id)
        assert reopened["status"] == "APPLYING"
        print("ATOMIC_STATUS_UPDATE_AND_REOPEN: PASS")

        bad = dict(reopened)
        bad["unexpected"] = "not allowed"

        try:
            journal.validate(bad)
        except JournalError:
            pass
        else:
            raise AssertionError("Unexpected field was accepted")

        print("STRICT_TOP_LEVEL_SCHEMA: PASS")

        bad = dict(reopened)
        bad["changes"] = [dict(reopened["changes"][0]), dict(reopened["changes"][0])]

        try:
            journal.validate(bad)
        except JournalError:
            pass
        else:
            raise AssertionError("Duplicate path was accepted")

        print("DUPLICATE_PATH_REJECTION: PASS")

        raw = first_path.read_text(encoding="utf-8")
        first_path.write_text(
            raw.replace('"format": 1', '"format": 1,\n  "format": 1'),
            encoding="utf-8",
        )

        try:
            journal.load(transaction_id)
        except JournalError:
            pass
        else:
            raise AssertionError("Duplicate JSON key was accepted")

        print("DUPLICATE_JSON_KEY_REJECTION: PASS")
        print("TEMPORARY_TEST_ONLY: YES")
        print("NO_PROJECT_FILES_TOUCHED: YES")


if __name__ == "__main__":
    run_tests()
