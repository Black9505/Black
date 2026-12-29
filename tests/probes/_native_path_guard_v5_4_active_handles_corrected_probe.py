import concurrent.futures
import importlib.util
import threading
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_4_corrected_probe",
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
temp = tempfile.TemporaryDirectory(prefix="black_v54_corrected_")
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

    # Record identities of the seven directory/root handles.
    directory_ids = {
        id(handle) for handle in guard._handles if handle.value
    }

    print("BASELINE_DIRECTORY_HANDLES:", len(directory_ids))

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
                f"Only {len(opened)}/{workers} workers opened files"
            )

        file_ids = {id(item.handle) for item in opened}

        report("ALL_EIGHT_FILE_HANDLES_OPEN", len(file_ids) == workers)
        report(
            "FILE_HANDLES_DISTINCT_FROM_DIRECTORY_HANDLES",
            len(file_ids) == workers and not (file_ids & directory_ids)
        )

        expected_ids = directory_ids | file_ids

        guard.close()

        report("GUARD_CLOSED_WITH_ACTIVE_FILES", guard._closed is True)
        report(
            "ALL_ACTIVE_FILE_HANDLES_CLOSED",
            all(item.handle.value is None for item in opened)
        )

        release_workers.set()

        for future in futures:
            try:
                future.result()
            except Exception as exc:
                worker_errors.append(repr(exc))

    report("WORKER_REPEAT_CLOSE_NO_ERRORS", len(worker_errors) == 0)

    for error in worker_errors:
        print("WORKER_ERROR:", error)

    report(
        "ALL_15_HANDLES_COUNTED",
        set(close_counts) == expected_ids and len(close_counts) == 15
    )

    report(
        "EACH_DIRECTORY_HANDLE_CLOSED_ONCE",
        all(close_counts.get(key) == 1 for key in directory_ids)
    )

    report(
        "EACH_FILE_HANDLE_CLOSED_ONCE",
        all(close_counts.get(key) == 1 for key in file_ids)
    )

    report(
        "NO_DUPLICATE_ACTUAL_CLOSE",
        all(count == 1 for count in close_counts.values())
    )

    report("GUARD_HANDLE_REGISTRY_EMPTY", len(guard._handles) == 0)
    report("CLEANUP_FLAG_CLEAR", guard._cleanup_failed is False)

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
    "V5_4_ACTIVE_HANDLES_CORRECTED_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
