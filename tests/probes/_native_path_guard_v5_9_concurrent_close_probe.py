import importlib.util
import tempfile
import threading
from collections import Counter
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_7_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_9_concurrent_close_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_close_handle = module.close_handle
passed = True

def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False


temp = tempfile.TemporaryDirectory(prefix="black_v59_concurrent_close_")
root = Path(temp.name)
nested = root / "level1" / "level2"
nested.mkdir(parents=True)
target = nested / "sample.txt"
target.write_bytes(b"V5_9_CONCURRENT_CLOSE")

guard = None
worker_errors = []
error_lock = threading.Lock()
count_lock = threading.Lock()
successful_closes = Counter()
close_attempts = Counter()

try:
    guard = module.NativePathGuard(str(root))
    item = guard.open_file("level1/level2/sample.txt")

    tracked_handles = list(guard._handles)
    tracked_ids = {id(handle) for handle in tracked_handles}

    report("TRACKED_HANDLES_UNIQUE", len(tracked_ids) == len(tracked_handles))

    def counted_close(handle):
        if handle is not None and handle.value:
            key = id(handle)

            with count_lock:
                close_attempts[key] += 1

            result = real_close_handle(handle)

            with count_lock:
                successful_closes[key] += 1

            return result

        return real_close_handle(handle)

    module.close_handle = counted_close

    worker_count = 16
    barrier = threading.Barrier(worker_count)
    threads = []

    def worker(worker_id):
        try:
            barrier.wait()

            if worker_id % 2 == 0:
                item.close()
            else:
                guard.close()

        except Exception as exc:
            with error_lock:
                worker_errors.append(
                    f"Worker {worker_id}: {exc!r}"
                )

    for worker_id in range(worker_count):
        thread = threading.Thread(
            target=worker,
            args=(worker_id,)
        )
        threads.append(thread)

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    module.close_handle = real_close_handle

    report("ALL_16_THREADS_COMPLETED", all(not t.is_alive() for t in threads))
    report("NO_WORKER_EXCEPTIONS", not worker_errors)

    if worker_errors:
        print("WORKER_ERRORS:")
        for error in worker_errors:
            print(error)

    report("GUARD_CLOSED", guard._closed is True)
    report("REGISTRY_EMPTY", len(guard._handles) == 0)

    report(
        "ALL_TRACKED_HANDLES_CLOSED",
        all(handle.value is None for handle in tracked_handles)
    )

    report(
        "EACH_HANDLE_CLOSED_EXACTLY_ONCE",
        all(successful_closes[id(handle)] == 1
            for handle in tracked_handles)
    )

    report(
        "NO_HANDLE_CLOSE_ATTEMPTED_TWICE",
        all(close_attempts[id(handle)] == 1
            for handle in tracked_handles)
    )

    print("TRACKED_HANDLE_COUNT:", len(tracked_handles))
    print("SUCCESSFUL_CLOSE_COUNT:", sum(successful_closes.values()))
    print("CLOSE_ATTEMPT_COUNT:", sum(close_attempts.values()))
    print("REGISTRY_AFTER_RACE:", len(guard._handles))

    # Повторяем закрытие после гонки.
    item.close()
    guard.close()

    report(
        "REPEATED_CLOSE_AFTER_RACE_SAFE",
        guard._closed is True and len(guard._handles) == 0
    )

    report(
        "CLEANUP_FLAG_CLEAR",
        guard._cleanup_failed is False
    )

finally:
    module.close_handle = real_close_handle

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_CLEANUP_ERROR:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "\nV5_9_CONCURRENT_CLOSE_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
