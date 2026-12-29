import importlib.util
import tempfile
import threading
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_16_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_7_regression_probe",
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

temp = tempfile.TemporaryDirectory(prefix="black_v57_regression_")
root = Path(temp.name)
nested = root / "level1" / "level2"
nested.mkdir(parents=True)
target = nested / "sample.txt"
target.write_bytes(b"V5_7_REGRESSION")

guard = None

try:
    guard = module.NativePathGuard(str(root))
    baseline = len(guard._handles)
    baseline_ids = {id(h) for h in guard._handles}

    print("BASELINE_REGISTRY_SIZE:", baseline)

    # 100 sequential open/close cycles.
    closed = 0
    errors = []

    for index in range(100):
        try:
            item = guard.open_file("level1/level2/sample.txt")
            item.close()

            if item.handle.value is None:
                closed += 1
            else:
                errors.append(f"Handle remains open at {index}")

        except Exception as exc:
            errors.append(f"Cycle {index}: {exc!r}")

    print("SEQUENTIAL_CYCLES:", 100)
    print("SEQUENTIAL_CLOSED:", closed)
    print("REGISTRY_AFTER_SEQUENTIAL:", len(guard._handles))

    report("100_SEQUENTIAL_CYCLES", not errors and closed == 100)
    report(
        "REGISTRY_RESTORED_AFTER_100_CYCLES",
        len(guard._handles) == baseline
    )
    report(
        "BASELINE_HANDLES_PRESERVED",
        {id(h) for h in guard._handles} == baseline_ids
    )

    if errors:
        print("FIRST_SEQUENTIAL_ERRORS:")
        for error in errors[:10]:
            print(error)

    # 8 workers, each performing 20 cycles.
    worker_errors = []
    worker_closed = []
    worker_lock = threading.Lock()

    def worker(worker_id):
        local_closed = 0
        local_errors = []

        for index in range(20):
            try:
                item = guard.open_file("level1/level2/sample.txt")
                item.close()

                if item.handle.value is None:
                    local_closed += 1
                else:
                    local_errors.append(
                        f"Worker {worker_id}, cycle {index}: still open"
                    )

            except Exception as exc:
                local_errors.append(
                    f"Worker {worker_id}, cycle {index}: {exc!r}"
                )

        with worker_lock:
            worker_closed.append(local_closed)
            worker_errors.extend(local_errors)

    threads = [
        threading.Thread(target=worker, args=(i,))
        for i in range(8)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    total_parallel_closed = sum(worker_closed)

    print("PARALLEL_WORKERS:", 8)
    print("PARALLEL_CYCLES_PER_WORKER:", 20)
    print("PARALLEL_CLOSED:", total_parallel_closed)
    print("REGISTRY_AFTER_PARALLEL:", len(guard._handles))

    report(
        "160_PARALLEL_CYCLES",
        not worker_errors and total_parallel_closed == 160
    )
    report(
        "REGISTRY_RESTORED_AFTER_PARALLEL",
        len(guard._handles) == baseline
    )

    if worker_errors:
        print("FIRST_PARALLEL_ERRORS:")
        for error in worker_errors[:10]:
            print(error)

    # Open two files and close the parent guard while both are active.
    active_a = guard.open_file("level1/level2/sample.txt")
    active_b = guard.open_file("level1/level2/sample.txt")

    active_handles = [
        active_a.handle,
        active_b.handle,
    ]

    report(
        "TWO_ACTIVE_FILES_OPEN",
        all(handle.value for handle in active_handles)
    )

    guard.close()

    report("GUARD_CLOSED_WITH_ACTIVE_FILES", guard._closed is True)
    report(
        "REGISTRY_EMPTY_AFTER_GUARD_CLOSE",
        len(guard._handles) == 0
    )
    report(
        "ACTIVE_FILE_HANDLES_CLOSED_BY_GUARD",
        all(handle.value is None for handle in active_handles)
    )

    # Closing wrappers after guard.close must be harmless.
    post_close_errors = []

    for item in (active_a, active_b):
        try:
            item.close()
        except Exception as exc:
            post_close_errors.append(repr(exc))

    report(
        "ACTIVE_WRAPPERS_CLOSE_AFTER_GUARD",
        not post_close_errors
    )

    guard.close()

    report(
        "REPEATED_GUARD_CLOSE_IS_SAFE",
        guard._closed is True and len(guard._handles) == 0
    )
    report(
        "CLEANUP_FLAG_CLEAR",
        guard._cleanup_failed is False
    )

    if post_close_errors:
        print("POST_CLOSE_ERRORS:", post_close_errors)

finally:
    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_CLEANUP_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_7_REGRESSION_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
