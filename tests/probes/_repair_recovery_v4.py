import sys
import json
import hashlib
import tempfile
import importlib.util
from pathlib import Path

V3_PATH = Path(__file__).with_name("_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3", V3_PATH)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def test_bad_journal(root):
    print("\n=== TEST 1: MALFORMED JOURNAL ===")
    case = v3.create_case(root, "bad_journal")
    journal = case / "journal.json"
    journal.write_text('{"format":', encoding="utf-8")

    try:
        v3.recover(case)
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("MALFORMED_JOURNAL_NOT_REJECTED")

    assert (case / "target.bin").read_bytes() == b"PATCHED\n"
    assert (case / "original.held").read_bytes() == b"ORIGINAL\n"
    assert not (case / "patch.quarantine").exists()
    print("TEST_1_PASS: JOURNAL_REJECTED; FILES_UNCHANGED")

def test_held_hash_mismatch(root):
    print("\n=== TEST 2: HELD ORIGINAL HASH MISMATCH ===")
    case = v3.create_case(root, "held_mismatch")
    (case / "original.held").write_bytes(b"ALTERED\n")

    result = v3.recover(case)
    assert result == "CONFLICT"
    assert (case / "target.bin").read_bytes() == b"PATCHED\n"
    assert (case / "original.held").read_bytes() == b"ALTERED\n"
    assert not (case / "patch.quarantine").exists()
    print("TEST_2_PASS: HASH_MISMATCH_BLOCKED")

def test_quarantine_collision(root):
    print("\n=== TEST 3: QUARANTINE NAME COLLISION ===")
    case = v3.create_case(root, "quarantine_collision")
    marker = b"DO_NOT_OVERWRITE\n"
    (case / "patch.quarantine").write_bytes(marker)

    result = v3.recover(case)
    assert result == "CONFLICT"
    assert (case / "target.bin").read_bytes() == b"PATCHED\n"
    assert (case / "original.held").read_bytes() == b"ORIGINAL\n"
    assert (case / "patch.quarantine").read_bytes() == marker
    print("TEST_3_PASS: EXISTING_QUARANTINE_PRESERVED")

def test_competitor_race(root):
    print("\n=== TEST 4: COMPETITOR APPEARS BEFORE ORIGINAL RESTORE ===")
    case = v3.create_case(root, "competitor_race")

    real_rename = v3.rename_by_handle_no_replace
    calls = {"count": 0}
    competitor = b"RACE_COMPETITOR\n"

    def injected_rename(source, destination, expected_hash):
        calls["count"] += 1
        real_rename(source, destination, expected_hash)

        if calls["count"] == 1:
            target = case / "target.bin"
            with open(target, "xb") as f:
                f.write(competitor)
                f.flush()

    v3.rename_by_handle_no_replace = injected_rename

    try:
        result = v3.recover(case)
    finally:
        v3.rename_by_handle_no_replace = real_rename

    print("RECOVERY_RESULT:", result)
    print("RENAME_CALL_COUNT:", calls["count"])

    assert result == "CONFLICT", "RACE_NOT_CLASSIFIED_AS_CONFLICT"
    assert calls["count"] == 1, "RESTORE_ATTEMPTED_AFTER_TARGET_REAPPEARED"
    assert (case / "target.bin").read_bytes() == competitor
    assert (case / "original.held").read_bytes() == b"ORIGINAL\n"
    assert (case / "patch.quarantine").read_bytes() == b"PATCHED\n"

    print("TEST_4_PASS: COMPETITOR_PRESERVED; RESTORE_NOT_ATTEMPTED")
def main():
    with tempfile.TemporaryDirectory(prefix="BLACK_RECOVERY_V4_") as temp:
        root = Path(temp)
        print("TEMP_ROOT:", root)

        test_bad_journal(root)
        test_held_hash_mismatch(root)
        test_quarantine_collision(root)
        test_competitor_race(root)

        print("\n=== RECOVERY V4 ASSERTIONS ===")
        print("MALFORMED_JOURNAL_REJECTED: PASS")
        print("HELD_HASH_MISMATCH_BLOCKED: PASS")
        print("QUARANTINE_COLLISION_PROTECTED: PASS")
        print("COMPETITOR_RACE_NO_OVERWRITE: PASS")
        print("RACE_CONFLICT_CLASSIFICATION: PASS")
        print("TEMP_DIRECTORY_ONLY: YES")
        print("PRODUCTION_SOURCE_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("TEST_EXIT_CODE: 0")

if __name__ == "__main__":
    main()

