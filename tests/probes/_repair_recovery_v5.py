import json
import tempfile
import threading
import traceback
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

def main():
    print("RECOVERY V5")
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")

    print("\n=== TEST A: JOURNAL FSYNC FAILURE ===")

    with tempfile.TemporaryDirectory(prefix="BLACK_RECOVERY_V5_A_") as temp:
        case = v3.create_case(Path(temp), "case_a")
        journal = case / "journal.json"
        tmp_journal = case / "journal.tmp"

        before = journal.read_bytes()
        before_data = json.loads(before.decode("utf-8"))
        updated = dict(before_data)
        updated["_v5_marker"] = "COMMITTED_AFTER_FAILURE"

        original_fsync = v3.os.fsync
        injected_error = None

        try:
            def failing_fsync(fd):
                raise OSError("INJECTED_FSYNC_FAILURE")
            v3.os.fsync = failing_fsync
            try:
                v3.write_journal(journal, updated)
            except OSError as exc:
                injected_error = str(exc)
        finally:
            v3.os.fsync = original_fsync

        after = journal.read_bytes()
        parsed = json.loads(after.decode("utf-8"))

        print("INJECTED_ERROR:", injected_error)
        print("OLD_JOURNAL_UNCHANGED:", before == after)
        print("OLD_JOURNAL_VALID_JSON:", True)
        print("OLD_JOURNAL_STATE:", parsed.get("state"))
        print("TEMP_JOURNAL_LEFT_BEHIND:", tmp_journal.exists())

        assert injected_error is not None
        assert before == after
        assert parsed.get("state") == before_data.get("state")
        assert tmp_journal.exists()

        v3.write_journal(journal, updated)
        committed = json.loads(journal.read_text(encoding="utf-8"))

        print("NORMAL_WRITE_AFTER_FAILURE:", committed.get("_v5_marker"))
        assert committed.get("_v5_marker") == "COMMITTED_AFTER_FAILURE"

        print("TEST_A_RESULT: PASS")

    print("\n=== TEST B: TWO CONCURRENT RECOVERY THREADS ===")

    with tempfile.TemporaryDirectory(prefix="BLACK_RECOVERY_V5_B_") as temp:
        case = v3.create_case(Path(temp), "case_b")

        target = case / "target.bin"
        held = case / "original.held"
        journal = case / "journal.json"

        original_bytes = held.read_bytes()
        patch_bytes = target.read_bytes()

        barrier = threading.Barrier(2)
        local = threading.local()
        original_write = v3.write_journal

        results = []
        errors = []
        lock = threading.Lock()

        def concurrent_write(*args, **kwargs):
            if not getattr(local, "waited", False):
                local.waited = True
                barrier.wait(timeout=10)
            return original_write(*args, **kwargs)

        def worker(name):
            try:
                result = v3.recover(case)
                with lock:
                    results.append((name, repr(result)))
            except Exception as exc:
                with lock:
                    errors.append((name, repr(exc), traceback.format_exc()))

        v3.write_journal = concurrent_write
        threads = [
            threading.Thread(target=worker, args=("RECOVERY_1",), daemon=True),
            threading.Thread(target=worker, args=("RECOVERY_2",), daemon=True)
        ]

        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
        finally:
            v3.write_journal = original_write

        alive = [t.name for t in threads if t.is_alive()]
        files = {
            str(p.relative_to(case)): p.read_bytes()
            for p in case.rglob("*") if p.is_file()
        }

        original_locations = [
            name for name, data in files.items() if data == original_bytes
        ]
        patch_locations = [
            name for name, data in files.items() if data == patch_bytes
        ]

        print("THREADS_STILL_RUNNING:", alive)
        print("CONCURRENT_RESULTS:", results)
        print("CONCURRENT_EXCEPTIONS:", [(x[0], x[1]) for x in errors])
        print("ORIGINAL_DATA_LOCATIONS:", original_locations)
        print("PATCH_DATA_LOCATIONS:", patch_locations)
        print("FINAL_FILES:", list(files.keys()))

        for name, error, trace in errors:
            print("\nTHREAD_ERROR:", name, error)
            print(trace)

        try:
            final_journal = json.loads(journal.read_text(encoding="utf-8"))
            journal_valid = True
            print("FINAL_JOURNAL_STATE:", final_journal.get("state"))
        except Exception as exc:
            journal_valid = False
            print("FINAL_JOURNAL_ERROR:", repr(exc))

        print("ORIGINAL_BYTES_PRESERVED:", bool(original_locations))
        print("PATCH_BYTES_PRESERVED:", bool(patch_locations))
        print("JOURNAL_VALID_JSON:", journal_valid)

        assert not alive, "THREADS_DID_NOT_FINISH"
        assert original_locations, "ORIGINAL_DATA_NOT_FOUND"
        assert patch_locations, "PATCH_DATA_NOT_FOUND"
        assert journal_valid, "JOURNAL_CORRUPTED"

        print("TEST_B_DATA_AND_JOURNAL_CHECK: PASS")
        print("TEST_B_EXCEPTIONS_DETECTED:", bool(errors))

    print("\n=== RECOVERY V5 SUMMARY ===")
    print("TEST_A: PASS")
    print("TEST_B_DATA_PRESERVATION: PASS")
    print("THREAD_LEVEL_CONCURRENCY_ONLY: YES")
    print("INTERPROCESS_LOCK_NOT_TESTED: YES")
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("RECOVERY_V5_FINISHED")

if __name__ == "__main__":
    main()
