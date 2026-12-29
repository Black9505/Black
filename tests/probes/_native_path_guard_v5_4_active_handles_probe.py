import concurrent.futures
import importlib.util
import threading
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_4_active_handles_probe",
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

workers = 8
temp = tempfile.TemporaryDirectory(prefix="black_v54_active_handles_")
root = Path(temp.name)
(root / "sample.txt").write_bytes(b"V5_4_ACTIVE_HANDLE_TEST")

guard = None
original_close = module.close_handle

opened = []
opened_lock = threading.Lock()
all_opened = threading.Event()
release_workers = threading.Event()
barrier = threading.Barrier(workers + 1)

close_counts = {}
count_lock = threading.Lock()
worker_errors = []

def tracked_close(handle):
    if handle is not None and handle.value:
        key = id(handle)
        with count_lock:
            close_counts[key] = close_counts.get(key, 0) + 1
    return original_close(handle)

def worker():
    barrier.wait()

    guarded = guard.open_file("sample.txt")

    with opened_lock:
        opened.append(guarded)
        if len(opened) == workers:
            all_opened.set()

    if not release_workers.wait(timeout=15):
        raise TimeoutError("Worker release timeout")

    guarded.close()

try:
    guard = module.NativePathGuard(str(root))
    baseline = len(guard._handles)
    print("BASELINE_HANDLE_COUNT:", baseline)

    module.close_handle = tracked_close

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=workers
    ) as executor:
        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        barrier.wait()

        if not all_opened.wait(timeout=15):
            raise TimeoutError(
                f"Not all workers opened files: {len(opened)}/{workers}"
            )

        report("ALL_EIGHT_FILE_HANDLES_OPEN", len(opened) == workers)

        report(
            "ALL_FILE_HANDLES_VALID_BEFORE_GUARD_CLOSE",
            all(item.handle is not None and item.handle.value for item in opened)
        )

        # Close the guard while all eight file handles are still held.
        guard.close()

        report("GUARD_CLOSED_WITH_ACTIVE_FILES", guard._closed is True)

        report(
            "ALL_ACTIVE_HANDLES_CLOSED_BY_GUARD",
            all(item.handle.value is None for item in opened)
        )

        release_workers.set()

        for future in futures:
            try:
                future.result()
            except Exception as exc:
                worker_errors.append(repr(exc))

    report("WORKER_REPEAT_CLOSE_NO_ERRORS", len(worker_errors) == 0)

    if worker_errors:
        for error in worker_errors:
            print("WORKER_ERROR:", error)

    report(
        "EACH_ACTIVE_HANDLE_CLOSED_EXACTLY_ONCE",
        len(close_counts) == workers and
        all(count == 1 for count in close_counts.values())
    )

    report(
        "GUARD_HANDLE_REGISTRY_EMPTY",
        len(guard._handles) == 0
    )

    report(
        "CLEANUP_FLAG_CLEAR",
        guard._cleanup_failed is False
    )

finally:
    release_workers.set()
    module.close_handle = original_close

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_GUARD_CLEANUP_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_4_ACTIVE_HANDLES_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
