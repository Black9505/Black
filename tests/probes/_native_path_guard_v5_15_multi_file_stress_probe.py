import importlib.util
import tempfile
import threading
from collections import Counter
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_10_multi_file_stress_probe",
    MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_close_handle = module.close_handle

ROUNDS = 10
FILES_PER_ROUND = 8
CALLERS_PER_FILE = 3
GUARD_CALLERS = 4

passed = True
total_handles = 0
total_close_attempts = 0
total_successful_closes = 0
total_worker_errors = 0


def report(name, ok):
    global passed
    print(f"{name}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        passed = False


temp = tempfile.TemporaryDirectory(
    prefix="black_v510_multi_file_stress_"
)
base = Path(temp.name)
module.close_handle = real_close_handle

try:
    for round_number in range(1, ROUNDS + 1):
        root = base / f"round_{round_number}"
        nested = root / "level1" / "level2"
        nested.mkdir(parents=True)

        wrappers = []

        for file_number in range(FILES_PER_ROUND):
            relative = (
                f"level1/level2/file_{file_number}.txt"
            )
            target = root / relative
            target.write_bytes(
                f"ROUND={round_number};FILE={file_number}".encode()
            )

        guard = module.NativePathGuard(str(root))

        for file_number in range(FILES_PER_ROUND):
            relative = (
                f"level1/level2/file_{file_number}.txt"
            )
            wrappers.append(guard.open_file(relative))

        tracked_handles = list(guard._handles)
        tracked_ids = {id(handle) for handle in tracked_handles}

        if len(tracked_ids) != len(tracked_handles):
            report(
                f"ROUND_{round_number}_UNIQUE_HANDLES",
                False
            )
            break

        attempts = Counter()
        successes = Counter()
        count_lock = threading.Lock()

        def counted_close(handle):
            if handle is not None and handle.value:
                key = id(handle)

                with count_lock:
                    attempts[key] += 1

                result = real_close_handle(handle)

                with count_lock:
                    successes[key] += 1

                return result

            return real_close_handle(handle)

        module.close_handle = counted_close

        worker_errors = []
        error_lock = threading.Lock()

        worker_count = (
            FILES_PER_ROUND * CALLERS_PER_FILE
            + GUARD_CALLERS
        )

        barrier = threading.Barrier(worker_count)
        threads = []

        def wrapper_worker(wrapper, worker_id):
            try:
                barrier.wait(timeout=20)
                wrapper.close()
            except Exception as exc:
                with error_lock:
                    worker_errors.append(
                        f"wrapper worker {worker_id}: {exc!r}"
                    )

        def guard_worker(worker_id):
            try:
                barrier.wait(timeout=20)
                guard.close()
            except Exception as exc:
                with error_lock:
                    worker_errors.append(
                        f"guard worker {worker_id}: {exc!r}"
                    )

        worker_id = 0

        for wrapper in wrappers:
            for _ in range(CALLERS_PER_FILE):
                thread = threading.Thread(
                    target=wrapper_worker,
                    args=(wrapper, worker_id),
                    daemon=True
                )
                threads.append(thread)
                worker_id += 1

        for index in range(GUARD_CALLERS):
            thread = threading.Thread(
                target=guard_worker,
                args=(index,),
                daemon=True
            )
            threads.append(thread)

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=30)

        alive = [thread for thread in threads if thread.is_alive()]

        module.close_handle = real_close_handle

        round_ok = True

        def check(name, condition):
            nonlocal_dummy = condition
            if not nonlocal_dummy:
                print(f"ROUND_{round_number}_{name}: FAIL")
                round_state[0] = False

        round_state = [True]

        check("ALL_THREADS_COMPLETED", not alive)
        check("NO_WORKER_ERRORS", not worker_errors)
        check("GUARD_CLOSED", guard._closed is True)
        check("REGISTRY_EMPTY", len(guard._handles) == 0)
        check(
            "ALL_HANDLES_CLOSED",
            all(handle.value is None for handle in tracked_handles)
        )
        check(
            "EACH_HANDLE_CLOSED_ONCE",
            all(
                attempts[id(handle)] == 1
                and successes[id(handle)] == 1
                for handle in tracked_handles
            )
        )
        check(
            "NO_EXTRA_CLOSE_ATTEMPTS",
            sum(attempts.values()) == len(tracked_handles)
        )
        check(
            "CLEANUP_FLAG_CLEAR",
            guard._cleanup_failed is False
        )

        if worker_errors:
            for error in worker_errors:
                print("WORKER_ERROR:", error)

        if alive:
            print("UNFINISHED_THREADS:", len(alive))

        total_handles += len(tracked_handles)
        total_close_attempts += sum(attempts.values())
        total_successful_closes += sum(successes.values())
        total_worker_errors += len(worker_errors)

        # Повторное закрытие всех wrappers и Guard.
        if not alive:
            try:
                for wrapper in wrappers:
                    wrapper.close()
                guard.close()
            except Exception as exc:
                print("REPEATED_CLOSE_ERROR:", repr(exc))
                round_state[0] = False

        check(
            "REPEATED_CLOSE_SAFE",
            guard._closed is True and len(guard._handles) == 0
        )

        report(
            f"ROUND_{round_number}",
            round_state[0]
        )

        if not round_state[0] or alive:
            break

    module.close_handle = real_close_handle

finally:
    module.close_handle = real_close_handle

    temp.cleanup()

print("\n===== V5.10 TOTALS =====")
print("ROUNDS_REQUESTED:", ROUNDS)
print("FILES_PER_ROUND:", FILES_PER_ROUND)
print("TOTAL_TRACKED_HANDLES:", total_handles)
print("TOTAL_CLOSE_ATTEMPTS:", total_close_attempts)
print("TOTAL_SUCCESSFUL_CLOSES:", total_successful_closes)
print("TOTAL_WORKER_ERRORS:", total_worker_errors)

report(
    "ALL_REQUESTED_ROUNDS_COMPLETED",
    passed and total_handles > 0
)
report(
    "GLOBAL_CLOSE_COUNTS_MATCH",
    total_close_attempts == total_handles
    and total_successful_closes == total_handles
)

print(
    "\nV5_10_MULTI_FILE_STRESS_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)

