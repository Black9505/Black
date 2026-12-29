import hashlib
import importlib.util
import os
import tempfile
import threading
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_18_candidate.py"
)
expected = "754e47638978a96013971d86df3ecec0b5e0170c105f492af050191911afd631"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
assert actual == expected, f"Candidate hash mismatch: {actual}"

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v518_fs_concurrency_probe",
    candidate
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

temp = tempfile.TemporaryDirectory(prefix="black_v518_fs_concurrency_")
root = Path(temp.name)
source = root / "sample.txt"
renamed = root / "renamed.txt"
source.write_bytes(b"V5.18_FILESYSTEM_CONCURRENCY_PROBE")

guard = None
errors = []
errors_lock = threading.Lock()
cleanup_ok = False

try:
    guard = module.NativePathGuard(str(root))
    base_handle_count = len(guard._handles)

    # Keep one guarded file open while testing external filesystem operations.
    held = guard.open_file("sample.txt")

    rename_blocked = False
    try:
        os.rename(source, renamed)
    except OSError as exc:
        rename_blocked = True
        print("RENAME_BLOCK_ERROR:", repr(exc))

    assert rename_blocked, "External rename was not blocked"
    assert source.exists() and not renamed.exists()
    print("EXTERNAL_RENAME_BLOCKED: PASS")

    delete_blocked = False
    try:
        os.unlink(source)
    except OSError as exc:
        delete_blocked = True
        print("DELETE_BLOCK_ERROR:", repr(exc))

    assert delete_blocked, "External delete was not blocked"
    assert source.exists()
    print("EXTERNAL_DELETE_BLOCKED: PASS")

    held.close()

    # Repeated concurrent open/close of the same file.
    worker_count = 8
    cycles_per_worker = 20
    barrier = threading.Barrier(worker_count)

    def worker(worker_id):
        try:
            barrier.wait()
            for cycle in range(cycles_per_worker):
                item = guard.open_file("sample.txt")
                try:
                    if not item.handle.value:
                        raise AssertionError(
                            f"Invalid handle in worker {worker_id}, cycle {cycle}"
                        )
                finally:
                    item.close()
        except Exception as exc:
            with errors_lock:
                errors.append((worker_id, repr(exc)))

    threads = [
        threading.Thread(target=worker, args=(index,))
        for index in range(worker_count)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    total_cycles = worker_count * cycles_per_worker
    print("THREADS:", worker_count)
    print("CYCLES_PER_THREAD:", cycles_per_worker)
    print("TOTAL_OPEN_CLOSE_CYCLES:", total_cycles)
    print("THREAD_ERRORS:", len(errors))

    for error in errors[:10]:
        print("THREAD_ERROR:", error)

    assert not errors, "Concurrent open/close produced errors"
    print("CONCURRENT_OPEN_CLOSE: PASS")

    protective_count = len(guard._protective_handles)
    expected_handle_count = base_handle_count + protective_count
    actual_handle_count = len(guard._handles)

    print("PROTECTIVE_CACHE_ENTRIES:", protective_count)
    print("BASE_HANDLE_COUNT:", base_handle_count)
    print("CURRENT_HANDLE_COUNT:", actual_handle_count)
    print("EXPECTED_HANDLE_COUNT:", expected_handle_count)

    assert protective_count == 1, (
        f"Expected one protective handle, found {protective_count}"
    )
    assert actual_handle_count == expected_handle_count, (
        "Working handles appear to remain registered after close"
    )
    print("HANDLE_REGISTRY_STABLE: PASS")

    guard.close()
    assert guard._closed
    assert guard._handles == []
    assert guard._protective_handles == {}
    assert guard._cleanup_pending_handles == {}
    print("GUARD_CLEANUP: PASS")

    # Once the guard is closed, filesystem operations should work normally.
    os.rename(source, renamed)
    assert renamed.exists() and not source.exists()
    print("RENAME_AFTER_GUARD_CLOSE: PASS")

    os.unlink(renamed)
    assert not renamed.exists()
    print("DELETE_AFTER_GUARD_CLOSE: PASS")

    cleanup_ok = True

finally:
    if guard is not None and not guard._closed:
        guard.close()
    temp.cleanup()

assert cleanup_ok
print("TEMPORARY_TEST_DATA_CLEANED: PASS")
print("V5.18 FILESYSTEM AND CONCURRENCY PROBE: PASS")
