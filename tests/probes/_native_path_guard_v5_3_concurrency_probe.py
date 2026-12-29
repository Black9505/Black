import concurrent.futures
import importlib.util
import threading
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_3_concurrency_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

passed = True

def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False

def live_handles(guard):
    return {
        id(handle)
        for handle in guard._handles
        if handle is not None and handle.value
    }

temp = tempfile.TemporaryDirectory(prefix="black_v53_concurrency_")
root = Path(temp.name)
sample = root / "sample.txt"
sample.write_bytes(b"V5_3_CONCURRENCY_TEST")

guard = None
original_close = module.close_handle

try:
    guard = module.NativePathGuard(str(root))
    baseline_live = live_handles(guard)

    print("BASELINE_LIVE_HANDLES:", len(baseline_live))

    # --------------------------------------------------
    # TEST 1: concurrent open/close cycles
    # --------------------------------------------------

    workers = 12
    cycles_per_worker = 25
    start_barrier = threading.Barrier(workers)

    def open_close_worker(worker_id):
        start_barrier.wait()

        completed = 0

        for cycle in range(cycles_per_worker):
            guarded = guard.open_file("sample.txt")

            if guarded.handle is None or not guarded.handle.value:
                raise AssertionError(
                    f"Worker {worker_id}: invalid handle at cycle {cycle}"
                )

            guarded.close()

            if guarded.handle.value is not None:
                raise AssertionError(
                    f"Worker {worker_id}: handle remained open"
                )

            completed += 1

        return completed

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=workers
    ) as executor:
        futures = [
            executor.submit(open_close_worker, i)
            for i in range(workers)
        ]

        results = [
            future.result()
            for future in futures
        ]

    total_cycles = sum(results)

    report(
        "CONCURRENT_OPEN_CLOSE_300_CYCLES",
        total_cycles == workers * cycles_per_worker
    )

    report(
        "NO_LIVE_HANDLE_LEAK_AFTER_CYCLES",
        live_handles(guard) == baseline_live
    )

    report(
        "GUARD_OPEN_AFTER_CONCURRENT_CYCLES",
        guard._closed is False
    )

    report(
        "CLEANUP_FLAG_CLEAR_AFTER_CYCLES",
        guard._cleanup_failed is False
    )

    # --------------------------------------------------
    # TEST 2: concurrent close of the SAME file handle
    # --------------------------------------------------

    guarded = guard.open_file("sample.txt")
    close_barrier = threading.Barrier(16)
    count_lock = threading.Lock()
    actual_close_attempts = {"count": 0}

    def tracked_close(handle):
        with count_lock:
            if handle is not None and handle.value:
                actual_close_attempts["count"] += 1

        return original_close(handle)

    module.close_handle = tracked_close

    def close_same_handle():
        close_barrier.wait()
        guarded.close()

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=16
    ) as executor:
        futures = [
            executor.submit(close_same_handle)
            for _ in range(16)
        ]

        for future in futures:
            future.result()

    module.close_handle = original_close

    report(
        "SAME_HANDLE_CLOSED_SUCCESSFULLY",
        guarded.handle.value is None
    )

    report(
        "SAME_HANDLE_ACTUAL_CLOSE_CALLED_ONCE",
        actual_close_attempts["count"] == 1
    )

    # --------------------------------------------------
    # TEST 3: concurrent NativePathGuard.close()
    # --------------------------------------------------

    close_guard_barrier = threading.Barrier(8)
    guard_close_errors = []

    def close_guard_worker():
        close_guard_barrier.wait()

        try:
            guard.close()
        except Exception as exc:
            guard_close_errors.append(repr(exc))

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=8
    ) as executor:
        futures = [
            executor.submit(close_guard_worker)
            for _ in range(8)
        ]

        for future in futures:
            future.result()

    report(
        "CONCURRENT_GUARD_CLOSE_NO_EXCEPTIONS",
        len(guard_close_errors) == 0
    )

    if guard_close_errors:
        for error in guard_close_errors:
            print("GUARD_CLOSE_ERROR:", error)

    report(
        "GUARD_CLOSED_AFTER_CONCURRENT_CLOSE",
        guard._closed is True
    )

    report(
        "ALL_GUARD_HANDLES_CLOSED",
        len(live_handles(guard)) == 0
    )

    report(
        "CLEANUP_FLAG_CLEAR_AT_END",
        guard._cleanup_failed is False
    )

finally:
    module.close_handle = original_close

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_GUARD_CLEANUP_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_3_CONCURRENCY_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
