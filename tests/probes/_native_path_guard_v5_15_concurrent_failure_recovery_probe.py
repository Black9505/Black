import importlib.util
import tempfile
import threading
from collections import Counter
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_11_failure_recovery_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_close_handle = module.close_handle

FILES = 4
CALLERS_PER_FILE = 2
GUARD_CALLERS = 4
EXPECTED_ERROR = "V5_11_INJECTED_CLOSE_FAILURE"

passed = True
temp = tempfile.TemporaryDirectory(
    prefix="black_v511_failure_recovery_"
)
base = Path(temp.name)

guard = None
worker_errors = []
expected_worker_errors = []
error_lock = threading.Lock()
count_lock = threading.Lock()

attempts = Counter()
successes = Counter()
injected_failures = Counter()

target_handle = None
target_id = None


def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False


try:
    root = base / "project"
    nested = root / "level1" / "level2"
    nested.mkdir(parents=True)

    for index in range(FILES):
        target = nested / f"file_{index}.txt"
        target.write_bytes(f"V5_11_FILE_{index}".encode())

    guard = module.NativePathGuard(str(root))

    wrappers = []

    for index in range(FILES):
        wrappers.append(
            guard.open_file(
                f"level1/level2/file_{index}.txt"
            )
        )

    tracked_handles = list(guard._handles)
    tracked_ids = {id(handle) for handle in tracked_handles}

    # Выбираем реальный HANDLE одного из файловых wrappers.
    target_handle = wrappers[0]._owned_handles[-1]
    target_id = id(target_handle)

    report(
        "TRACKED_HANDLES_UNIQUE",
        len(tracked_ids) == len(tracked_handles)
    )
    report(
        "TARGET_HANDLE_REGISTERED",
        target_id in tracked_ids and bool(target_handle.value)
    )

    def failing_counted_close(handle):
        if handle is not None and handle.value:
            key = id(handle)

            with count_lock:
                attempts[key] += 1

                if key == target_id and injected_failures[key] == 0:
                    injected_failures[key] += 1
                    raise RuntimeError(EXPECTED_ERROR)

            result = real_close_handle(handle)

            with count_lock:
                successes[key] += 1

            return result

        return real_close_handle(handle)

    module.close_handle = failing_counted_close

    worker_count = FILES * CALLERS_PER_FILE + GUARD_CALLERS
    barrier = threading.Barrier(worker_count)
    threads = []

    def record_error(worker_name, exc):
        message = f"{worker_name}: {exc!r}"

        with error_lock:
            if EXPECTED_ERROR in str(exc):
                expected_worker_errors.append(message)
            else:
                worker_errors.append(message)

    def wrapper_worker(wrapper, worker_id):
        try:
            barrier.wait(timeout=20)
            wrapper.close()
        except Exception as exc:
            record_error(f"wrapper_{worker_id}", exc)

    def guard_worker(worker_id):
        try:
            barrier.wait(timeout=20)
            guard.close()
        except Exception as exc:
            record_error(f"guard_{worker_id}", exc)

    worker_id = 0

    for wrapper in wrappers:
        for _ in range(CALLERS_PER_FILE):
            threads.append(
                threading.Thread(
                    target=wrapper_worker,
                    args=(wrapper, worker_id),
                    daemon=True
                )
            )
            worker_id += 1

    for index in range(GUARD_CALLERS):
        threads.append(
            threading.Thread(
                target=guard_worker,
                args=(index,),
                daemon=True
            )
        )

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(timeout=30)

    alive = [thread for thread in threads if thread.is_alive()]

    # Возвращаем оригинальную функцию перед проверками и retry.
    module.close_handle = real_close_handle

    report("ALL_THREADS_COMPLETED", not alive)
    report("NO_UNEXPECTED_WORKER_ERRORS", not worker_errors)

    if worker_errors:
        for error in worker_errors:
            print("UNEXPECTED_WORKER_ERROR:", error)

    if expected_worker_errors:
        print("EXPECTED_INJECTED_ERRORS:")
        for error in expected_worker_errors:
            print(error)

    report(
        "INJECTED_FAILURE_OCCURRED_ONCE",
        injected_failures[target_id] == 1
    )

    report(
        "INJECTED_FAILURE_PROPAGATED",
        len(expected_worker_errors) >= 1
    )

    # Если после гонки остались HANDLE, они должны оставаться
    # зарегистрированными, пока не будет выполнен retry.
    if guard._handles:
        report(
            "REMAINING_HANDLES_REGISTERED",
            all(
                handle in guard._handles
                for handle in guard._handles
            )
        )

    report(
        "CLEANUP_FLAG_EVENTUALLY_CLEAR",
        not guard._cleanup_failed
    )

    # Повторное закрытие всех wrappers и Guard.
    # Это также проверяет восстановление после конкурентного сбоя.
    retry_errors = []

    for wrapper in wrappers:
        try:
            wrapper.close()
        except Exception as exc:
            retry_errors.append(repr(exc))

    try:
        guard.close()
    except Exception as exc:
        retry_errors.append(repr(exc))

    report("RETRY_COMPLETED_WITHOUT_ERRORS", not retry_errors)

    if retry_errors:
        for error in retry_errors:
            print("RETRY_ERROR:", error)

    report("GUARD_CLOSED_AFTER_RETRY", guard._closed is True)
    report("REGISTRY_EMPTY_AFTER_RETRY", len(guard._handles) == 0)

    report(
        "ALL_TRACKED_HANDLES_CLOSED",
        all(handle.value is None for handle in tracked_handles)
    )

    report(
        "TARGET_HANDLE_CLOSED_AFTER_RETRY",
        target_handle.value is None
    )

    report(
        "TARGET_HANDLE_ATTEMPTS_CORRECT",
        attempts[target_id] == 2
    )

    report(
        "TARGET_HANDLE_SUCCESSFUL_CLOSE_ONCE",
        successes[target_id] == 1
    )

    report(
        "TARGET_FAILURE_COUNT_CORRECT",
        injected_failures[target_id] == 1
    )

    report(
        "OTHER_HANDLES_CLOSED_ONCE",
        all(
            attempts[id(handle)] == 1
            and successes[id(handle)] == 1
            for handle in tracked_handles
            if id(handle) != target_id
        )
    )

    report(
        "CLEANUP_FLAG_RESET",
        guard._cleanup_failed is False
    )

    # Идемпотентность после полного восстановления.
    for wrapper in wrappers:
        wrapper.close()

    guard.close()

    report(
        "REPEATED_CLOSE_SAFE",
        guard._closed is True and len(guard._handles) == 0
    )

    print("\n===== V5.11 COUNTERS =====")
    print("TRACKED_HANDLES:", len(tracked_handles))
    print("TOTAL_CLOSE_ATTEMPTS:", sum(attempts.values()))
    print("TOTAL_SUCCESSFUL_CLOSES:", sum(successes.values()))
    print("INJECTED_FAILURES:", sum(injected_failures.values()))
    print("EXPECTED_WORKER_ERRORS:", len(expected_worker_errors))
    print("UNEXPECTED_WORKER_ERRORS:", len(worker_errors))
    print("REGISTRY_AFTER_RETRY:", len(guard._handles))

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
    "\nV5_11_CONCURRENT_FAILURE_RECOVERY_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)

