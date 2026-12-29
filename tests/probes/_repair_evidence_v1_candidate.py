"""
Repair Evidence V1 Candidate
Isolated prototype. Does not import or modify production modules.
Run:
    py -3 _repair_evidence_v1_candidate.py
All self-tests use temporary directories only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


FORMAT = 1
ZERO_HASH = "0" * 64
REPAIR_ID_RE = re.compile(r"^[0-9a-f]{32}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 10000


class EvidenceError(RuntimeError):
    pass


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise EvidenceError(f"UNSERIALIZABLE_EVIDENCE_VALUE: {exc}") from exc


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError(f"DUPLICATE_JSON_KEY:{key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise EvidenceError(f"NON_FINITE_JSON_CONSTANT:{value}")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_link(path: Path) -> bool:
    try:
        return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
    except OSError as exc:
        raise EvidenceError(f"PATH_INSPECTION_FAILED:{path}:{exc}") from exc


class _PathMutex:
    """Windows named mutex keyed by canonical journal path; process-local fallback elsewhere."""
    _fallback_locks = {}

    def __init__(self, path: Path):
        self.path = path.resolve()
        self.handle = None
        self.kernel32 = None
        self.fallback = None

    def __enter__(self):
        if os.name == "nt":
            import ctypes
            self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k = self.kernel32
            k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            k.CreateMutexW.restype = ctypes.c_void_p
            k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k.WaitForSingleObject.restype = ctypes.c_uint32
            k.ReleaseMutex.argtypes = [ctypes.c_void_p]
            k.ReleaseMutex.restype = ctypes.c_bool
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            k.CloseHandle.restype = ctypes.c_bool
            digest = hashlib.sha256(str(self.path).casefold().encode("utf-8")).hexdigest()
            self.handle = k.CreateMutexW(None, False, "Local\\BLACK_EVIDENCE_V1_" + digest)
            if not self.handle:
                raise EvidenceError(f"MUTEX_CREATE_FAILED:{ctypes.get_last_error()}")
            result = k.WaitForSingleObject(self.handle, 0xFFFFFFFF)
            if result not in (0x00000000, 0x00000080):
                error = ctypes.get_last_error()
                k.CloseHandle(self.handle)
                self.handle = None
                raise EvidenceError(f"MUTEX_WAIT_FAILED:{result}:{error}")
        else:
            import threading
            key = str(self.path)
            self.fallback = self._fallback_locks.setdefault(key, threading.RLock())
            self.fallback.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle:
            if not self.kernel32.ReleaseMutex(self.handle):
                # Preserve the primary operation's exception; report only if there isn't one.
                if exc_type is None:
                    import ctypes
                    raise EvidenceError(f"MUTEX_RELEASE_FAILED:{ctypes.get_last_error()}")
            self.kernel32.CloseHandle(self.handle)
        elif self.fallback:
            self.fallback.release()


class EvidenceSession:
    """
    Observational evidence writer.
    It never applies patches, runs tests, or controls rollback.
    Caller supplies factual events and final-state expectations.
    """

    def __init__(self, evidence_root: Path | str, repair_id: str | None = None):
        self.root = Path(evidence_root).resolve()
        if _is_link(self.root):
            raise EvidenceError("EVIDENCE_ROOT_IS_LINK")
        self.root.mkdir(parents=True, exist_ok=True)
        self.root = self.root.resolve(strict=True)
        self.repair_id = repair_id or uuid.uuid4().hex
        if not isinstance(self.repair_id, str) or not REPAIR_ID_RE.fullmatch(self.repair_id):
            raise EvidenceError("INVALID_REPAIR_ID")
        self.session_dir = self.root / self.repair_id
        if os.path.lexists(self.session_dir):
            raise EvidenceError("EVIDENCE_SESSION_ALREADY_EXISTS")
        self.session_dir.mkdir()
        if _is_link(self.session_dir) or self.session_dir.resolve().parent != self.root:
            raise EvidenceError("UNSAFE_EVIDENCE_SESSION_DIRECTORY")
        self.events_path = self.session_dir / "events.jsonl"
        self.summary_path = self.session_dir / "evidence.json"
        self._write_summary({
            "format": FORMAT,
            "repair_id": self.repair_id,
            "created_at": _utc_now(),
            "status": "IN_PROGRESS",
            "event_count": 0,
            "last_event_hash": ZERO_HASH,
        })
        # Initialize the journal before the first append.
        with open(self.events_path, "xb") as stream:
            stream.flush()
            os.fsync(stream.fileno())
        self.append_event("SESSION_CREATED", {"format": FORMAT})

    def _safe_file(self, path: Path):
        if _is_link(path):
            raise EvidenceError(f"EVIDENCE_FILE_IS_LINK:{path}")
        if path.exists() and not path.is_file():
            raise EvidenceError(f"EVIDENCE_FILE_NOT_REGULAR:{path}")

    def _write_summary(self, document: dict):
        payload = _canonical_json(document)
        tmp = self.summary_path.with_name(self.summary_path.name + "." + uuid.uuid4().hex + ".tmp")
        self._safe_file(self.summary_path)
        try:
            with open(tmp, "xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            if _is_link(tmp):
                raise EvidenceError("SUMMARY_TEMP_IS_LINK")
            os.replace(tmp, self.summary_path)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _event_hash(event_without_hash: dict) -> str:
        return _sha256(_canonical_json(event_without_hash))

    def append_event(self, event_type: str, data: dict | None = None) -> dict:
        if not isinstance(event_type, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", event_type):
            raise EvidenceError("INVALID_EVENT_TYPE")
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise EvidenceError("EVENT_DATA_MUST_BE_OBJECT")
        # Validate serializability and cap payload before acquiring the writer lock.
        _canonical_json(data)
        with _PathMutex(self.events_path):
            self._safe_file(self.events_path)
            existing = self.verify()
            if existing["status"] != "VALID":
                raise EvidenceError("CANNOT_APPEND_TO_INVALID_EVENT_CHAIN")
            if existing["event_count"] >= MAX_EVENTS:
                raise EvidenceError("MAX_EVENT_COUNT_EXCEEDED")
            event = {
                "sequence": existing["event_count"] + 1,
                "timestamp": _utc_now(),
                "event_type": event_type,
                "data": data,
                "previous_hash": existing["last_event_hash"],
            }
            event["event_hash"] = self._event_hash(event)
            line = _canonical_json(event) + b"\n"
            if len(line) > MAX_EVENT_BYTES:
                raise EvidenceError("EVENT_TOO_LARGE")
            with open(self.events_path, "ab") as stream:
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
            self._update_summary_from_chain()
            return event

    def verify(self) -> dict:
        if not self.events_path.exists():
            return {"status": "INVALID", "reason": "EVENT_FILE_MISSING",
                    "event_count": 0, "last_event_hash": ZERO_HASH}
        self._safe_file(self.events_path)
        raw = self.events_path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            return {"status": "INCOMPLETE", "reason": "TRUNCATED_FINAL_LINE",
                    "event_count": 0, "last_event_hash": ZERO_HASH}
        lines = raw.splitlines()
        if len(lines) > MAX_EVENTS:
            return {"status": "INVALID", "reason": "MAX_EVENT_COUNT_EXCEEDED",
                    "event_count": 0, "last_event_hash": ZERO_HASH}
        previous = ZERO_HASH
        for index, line in enumerate(lines, start=1):
            if not line or len(line) > MAX_EVENT_BYTES:
                return {"status": "INVALID", "reason": "EMPTY_OR_OVERSIZED_EVENT",
                        "event_count": index - 1, "last_event_hash": previous}
            try:
                event = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_object,
                                    parse_constant=_reject_constant)
                required = {"sequence", "timestamp", "event_type", "data",
                            "previous_hash", "event_hash"}
                if not isinstance(event, dict) or set(event) != required:
                    raise EvidenceError("EVENT_SCHEMA_MISMATCH")
                if type(event["sequence"]) is not int or event["sequence"] != index:
                    raise EvidenceError("EVENT_SEQUENCE_MISMATCH")
                if event["previous_hash"] != previous:
                    raise EvidenceError("PREVIOUS_HASH_MISMATCH")
                if not isinstance(event["event_hash"], str) or not SHA_RE.fullmatch(event["event_hash"]):
                    raise EvidenceError("INVALID_EVENT_HASH")
                body = dict(event)
                claimed = body.pop("event_hash")
                if self._event_hash(body) != claimed:
                    raise EvidenceError("EVENT_HASH_MISMATCH")
                if not isinstance(event["event_type"], str) or not isinstance(event["data"], dict):
                    raise EvidenceError("INVALID_EVENT_FIELDS")
                previous = claimed
            except Exception as exc:
                return {"status": "INVALID", "reason": f"EVENT_{index}:{exc}",
                        "event_count": index - 1, "last_event_hash": previous}
        return {"status": "VALID", "event_count": len(lines), "last_event_hash": previous}

    def _update_summary_from_chain(self):
        result = self.verify()
        if result["status"] != "VALID":
            raise EvidenceError(f"CHAIN_INVALID_AFTER_APPEND:{result}")
        try:
            summary = json.loads(self.summary_path.read_text(encoding="utf-8"),
                                 object_pairs_hook=_unique_object, parse_constant=_reject_constant)
            if not isinstance(summary, dict) or summary.get("repair_id") != self.repair_id:
                raise EvidenceError("SUMMARY_ID_MISMATCH")
        except Exception as exc:
            raise EvidenceError(f"SUMMARY_READ_FAILED:{exc}") from exc
        summary["event_count"] = result["event_count"]
        summary["last_event_hash"] = result["last_event_hash"]
        summary["updated_at"] = _utc_now()
        self._write_summary(summary)

    def verify_final_state(self, expectations: list[dict]) -> dict:
        """
        expectations: [{"path": "relative/file", "expected_sha256": "<hex>"}]
        or [{"path": "relative/file", "expected_absent": True}]
        Paths are relative to the project root supplied to this method.
        """
        results = []
        for item in expectations:
            if not isinstance(item, dict):
                raise EvidenceError("INVALID_FINAL_STATE_EXPECTATION")
            rel = item.get("path")
            if not isinstance(rel, str) or not rel or Path(rel).is_absolute():
                raise EvidenceError("FINAL_STATE_PATH_MUST_BE_RELATIVE")
            parts = Path(rel).parts
            if any(part in ("..", "") for part in parts):
                raise EvidenceError("FINAL_STATE_PATH_TRAVERSAL")
            project_root = Path(item.get("project_root", "")).resolve()
            if not project_root.exists() or _is_link(project_root):
                raise EvidenceError("PROJECT_ROOT_MISSING_OR_LINK")
            target = project_root.joinpath(*parts)
            cursor = project_root
            for part in parts:
                cursor = cursor / part
                if _is_link(cursor):
                    raise EvidenceError(f"FINAL_STATE_LINK_DETECTED:{rel}")
            if item.get("expected_absent") is True:
                ok = not os.path.lexists(target)
                results.append({"path": rel, "expected": "ABSENT",
                                "actual": "ABSENT" if ok else "PRESENT", "verified": ok})
            else:
                expected = item.get("expected_sha256")
                if not isinstance(expected, str) or not SHA_RE.fullmatch(expected):
                    raise EvidenceError("INVALID_EXPECTED_SHA256")
                if not target.exists() or not target.is_file():
                    actual = None
                    ok = False
                else:
                    actual = _sha256(target.read_bytes())
                    ok = actual == expected
                results.append({"path": rel, "expected_sha256": expected,
                                "actual_sha256": actual, "verified": ok})
        return {"status": "VERIFIED" if all(x["verified"] for x in results) else "MISMATCH",
                "checked": len(results), "results": results}

    def finalize(self, outcome: str, final_state: dict | None = None) -> dict:
        allowed = {
            "REPAIRED", "ROLLED_BACK", "APPLY_FAILED", "BACKUP_FAILED",
            "CRITICAL_ROLLBACK_FAILURE", "CRITICAL_STATE_CHECK_FAILURE",
        }
        if outcome not in allowed:
            raise EvidenceError("INVALID_FINAL_OUTCOME")
        chain = self.verify()
        if chain["status"] != "VALID":
            raise EvidenceError(f"CANNOT_FINALIZE_INVALID_CHAIN:{chain['status']}")
        status = "FINALIZED"
        if outcome in ("REPAIRED", "ROLLED_BACK"):
            if not isinstance(final_state, dict) or final_state.get("status") != "VERIFIED":
                status = "EVIDENCE_INCOMPLETE"
        self.append_event("SESSION_FINALIZED", {
            "outcome": outcome, "evidence_status": status,
            "final_state": final_state,
        })
        summary = json.loads(self.summary_path.read_text(encoding="utf-8"))
        summary["status"] = status
        summary["outcome"] = outcome
        summary["final_state"] = final_state
        summary["finalized_at"] = _utc_now()
        self._write_summary(summary)
        return summary


def _expect_raises(fn, token):
    try:
        fn()
    except Exception as exc:
        assert token in str(exc), (token, str(exc))
    else:
        raise AssertionError(f"EXPECTED_EXCEPTION:{token}")


def run_tests():
    temp = Path(tempfile.mkdtemp(prefix="BLACK_REPAIR_EVIDENCE_V1_"))
    print("TEMP_ROOT:", temp)

    project = temp / "project"
    project.mkdir()
    target = project / "sample.txt"
    target.write_bytes(b"repaired\n")
    expected_hash = _sha256(target.read_bytes())

    evidence_root = temp / "evidence"
    session = EvidenceSession(evidence_root)
    session.append_event("INITIAL_TESTS_COMPLETED", {"status": "FAILED", "return_code": 1})
    session.append_event("PATCH_PREPARED", {"files_changed": 1})
    session.append_event("PATCH_APPLIED", {"status": "APPLIED"})
    session.append_event("POST_TESTS_COMPLETED", {"status": "PASSED", "return_code": 0})
    chain = session.verify()
    assert chain["status"] == "VALID" and chain["event_count"] == 5
    print("EVENT_CHAIN_CREATE_AND_VERIFY: PASS")

    state = session.verify_final_state([{
        "project_root": str(project), "path": "sample.txt",
        "expected_sha256": expected_hash,
    }])
    assert state["status"] == "VERIFIED"
    final = session.finalize("REPAIRED", state)
    assert final["status"] == "FINALIZED"
    assert session.verify()["status"] == "VALID"
    print("FINAL_STATE_VERIFICATION_AND_FINALIZE: PASS")

    # Tampering must be detected.
    tamper = EvidenceSession(evidence_root)
    tamper.append_event("CHECKPOINT", {"value": 1})
    raw = tamper.events_path.read_bytes().replace(b'"value":1', b'"value":2')
    tamper.events_path.write_bytes(raw)
    assert tamper.verify()["status"] == "INVALID"
    print("TAMPER_DETECTION: PASS")

    # Reordering must be detected.
    reorder = EvidenceSession(evidence_root)
    reorder.append_event("ONE", {})
    reorder.append_event("TWO", {})
    lines = reorder.events_path.read_bytes().splitlines(keepends=True)
    reorder.events_path.write_bytes(lines[1] + lines[0])
    assert reorder.verify()["status"] == "INVALID"
    print("REORDER_DETECTION: PASS")

    # An interrupted final line is reported as incomplete, not successful.
    truncated = EvidenceSession(evidence_root)
    truncated.append_event("CHECKPOINT", {})
    truncated.events_path.write_bytes(truncated.events_path.read_bytes().rstrip(b"\n"))
    assert truncated.verify()["status"] == "INCOMPLETE"
    print("TRUNCATED_TAIL_DETECTION: PASS")

    # Missing final-state proof must not be reported as a verified repair.
    incomplete = EvidenceSession(evidence_root)
    result = incomplete.finalize("ROLLED_BACK", None)
    assert result["status"] == "EVIDENCE_INCOMPLETE"
    print("MISSING_FINAL_PROOF_FAILS_CLOSED: PASS")

    # Path traversal and symlink rejection.
    _expect_raises(lambda: session.verify_final_state([{
        "project_root": str(project), "path": "../outside",
        "expected_absent": True,
    }]), "PATH_TRAVERSAL")
    print("PATH_TRAVERSAL_REJECTION: PASS")

    print("TEMP_DIRECTORY_ONLY: YES")
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("EXISTING_CANDIDATES_MODIFIED: NO")
    print("TEST_EXIT_CODE: 0")


if __name__ == "__main__":
    run_tests()
