import importlib.util
import tempfile
import threading
from collections import Counter
from pathlib import Path

CANDIDATE = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

ROUNDS = 10
FILES_PER_ROUND = 8
CLOSERS_PER_FILE = 3

def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"{message}: PASS")

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_13_candidate",
    CANDIDATE,
)

if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load candidate module")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

total_files = 0
total_injected_failures = 0
total_worker_errors = 0
total_handles_seen = 0

with tempfile.TemporaryDirectory(prefix="native_guard_v513_") as temp:
    project = Path(temp)
    guard = module.NativePathGuard(project)

    baseline_ids = {id(handle) for handle in guard._handles}
    baseline_count = len(guard._handles)

    print("INITIAL_REGISTRY_SIZE:", baseline_count)

    for round_number in range(1, ROUNDS + 1):
        wrappers = []

        for index in range(FILES_PER_ROUND):
            directory = (
                project
                / f"round_{round_number}"
                / f"nested_{index}"
                / "inner"
            )
            directory.mkdir(parents=True, exist_ok=True)

            file_path = directory / f"file_{index}.txt"
            file_path.write_text(
                f"V5.13 round {round_number}, file {index}",
                encoding="utf-8",
            )

            relative_path = (
                f"round_{round_number}/nested_{index}/inner/file_{index}.txt"
            )

            wrappers.append(guard.open_file(relative_path))

        round_handles = list(guard._handles)
        round_ids = {id(handle) for handle in round_handles}
        new_handles = [
            handle for handle in round_handles
            if id(handle) not in baseline_ids
        ]

        check(
            len(round_handles) >= baseline_count,
            f"ROUND_{round_number}_HANDLES_REGISTERED",
        )

        # Цель сбоя — последний файловый HANDLE восьмого wrapper.
        target = wrappers[-1]._owned_handles[-1]
        target_id = id(target)

        check(
            target_id in round_ids and bool(target.value),
            f"ROUND_{round_number}_TARGET_VALID",
        )

        real_close_handle = module.close_handle
        lock = threading.Lock()

        attempts = Counter()
        successes = Counter()
        injected = Counter()
        errors = []
        unexpected = []

        def injected_close_handle(handle):
            handle_id = id(handle)

            with lock:
                is_open = bool(handle.value)

                if is_open:
                    attempts[handle_id] += 1

                    if handle_id == target_id and injected[handle_id] == 0:
                        injected[handle_id] += 1
                        raise RuntimeError(
                            f"V5_13_INJECTED_FAILURE_ROUND_{round_number}"
                        )

            result = real_close_handle(handle)

            with lock:
                if is_open:
                    successes[handle_id] += 1

            return result

        module.close_handle = injected_close_handle

        worker_count = FILES_PER_ROUND * CLOSERS_PER_FILE
        barrier = threading.Barrier(worker_count)
        threads = []

        def worker(label, wrapper):
            try:
                barrier.wait(timeout=20)
                wrapper.close()
            except Exception as exc:
                message = f"{label}: {type(exc).__name__}: {exc}"

                with lock:
                    errors.append(message)

                    if "V5_13_INJECTED_FAILURE_" not in str(exc):
                        unexpected.append(message)

        for file_index, wrapper in enumerate(wrappers):
            for caller_index in range(CLOSERS_PER_FILE):
                threads.append(
                    threading.Thread(
                        target=worker,
                        args=(
                            f"r{round_number}_f{file_index}_c{caller_index}",
                            wrapper,
                        ),
                        daemon=True,
                    )
                )

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=30)

        alive = [thread.name for thread in threads if thread.is_alive()]

        check(
            not alive,
            f"ROUND_{round_number}_ALL_THREADS_COMPLETED",
        )

        # Дополнительный recovery вызов — безопасен, даже если
        # один из конкурентных callers уже восстановил wrapper.
        try:
            wrappers[-1].close()
        except Exception as exc:
            unexpected.append(
                f"round_{round_number}_recovery: {type(exc).__name__}: {exc}"
            )

        module.close_handle = real_close_handle

        check(
            injected[target_id] == 1,
            f"ROUND_{round_number}_FAILURE_INJECTED_ONCE",
        )

        check(
            attempts[target_id] == 2,
            f"ROUND_{round_number}_TARGET_ATTEMPTED_TWICE",
        )

        check(
            successes[target_id] == 1,
            f"ROUND_{round_number}_TARGET_CLOSED_ONCE",
        )

        check(
            not unexpected,
            f"ROUND_{round_number}_NO_UNEXPECTED_ERRORS",
        )

        check(
            all(not handle.value for handle in new_handles),
            f"ROUND_{round_number}_ALL_NEW_HANDLES_CLOSED",
        )

        current_ids = {id(handle) for handle in guard._handles}

        check(
            current_ids == baseline_ids,
            f"ROUND_{round_number}_REGISTRY_RESTORED",
        )

        check(
            len(guard._handles) == baseline_count,
            f"ROUND_{round_number}_NO_REGISTRY_GROWTH",
        )

        check(
            not guard._cleanup_failed,
            f"ROUND_{round_number}_CLEANUP_FLAG_CLEAR",
        )

        total_files += len(wrappers)
        total_injected_failures += sum(injected.values())
        total_worker_errors += len(errors)
        total_handles_seen += len(new_handles)

        print(
            f"ROUND_{round_number}_SUMMARY: "
            f"files={len(wrappers)}, "
            f"new_handles={len(new_handles)}, "
            f"errors={len(errors)}, "
            f"registry={len(guard._handles)}"
        )

    # Финальный этап: конкурентное закрытие активных wrappers
    # одновременно с многократными вызовами Guard.close().
    final_wrappers = []

    for index in range(4):
        directory = project / "final" / f"nested_{index}"
        directory.mkdir(parents=True, exist_ok=True)

        file_path = directory / f"active_{index}.txt"
        file_path.write_text("final concurrent close", encoding="utf-8")

        final_wrappers.append(
            guard.open_file(f"final/nested_{index}/active_{index}.txt")
        )

    final_tracked = list(guard._handles)
    final_ids = {id(handle) for handle in final_tracked}

    final_real_close = module.close_handle
    final_attempts = Counter()
    final_successes = Counter()
    final_lock = threading.Lock()

    def final_counting_close(handle):
        handle_id = id(handle)

        with final_lock:
            is_open = bool(handle.value)
            if is_open:
                final_attempts[handle_id] += 1

        result = final_real_close(handle)

        with final_lock:
            if is_open:
                final_successes[handle_id] += 1

        return result

    module.close_handle = final_counting_close

    final_worker_count = 12
    final_barrier = threading.Barrier(final_worker_count)
    final_errors = []
    final_threads = []

    def final_worker(label, operation):
        try:
            final_barrier.wait(timeout=20)
            operation()
        except Exception as exc:
            final_errors.append(
                f"{label}: {type(exc).__name__}: {exc}"
            )

    for index, wrapper in enumerate(final_wrappers):
        final_threads.append(
            threading.Thread(
                target=final_worker,
                args=(f"final_wrapper_{index}", wrapper.close),
                daemon=True,
            )
        )

    for index in range(8):
        final_threads.append(
            threading.Thread(
                target=final_worker,
                args=(f"final_guard_{index}", guard.close),
                daemon=True,
            )
        )

    for thread in final_threads:
        thread.start()

    for thread in final_threads:
        thread.join(timeout=30)

    module.close_handle = final_real_close

    check(
        not any(thread.is_alive() for thread in final_threads),
        "FINAL_ALL_THREADS_COMPLETED",
    )

    check(
        not final_errors,
        "FINAL_NO_WORKER_ERRORS",
    )

    check(
        guard._closed,
        "FINAL_GUARD_CLOSED",
    )

    check(
        len(guard._handles) == 0,
        "FINAL_REGISTRY_EMPTY",
    )

    check(
        all(not handle.value for handle in final_tracked),
        "FINAL_ALL_HANDLES_CLOSED",
    )

    check(
        all(final_successes[item] == 1 for item in final_ids),
        "FINAL_EACH_HANDLE_CLOSED_ONCE",
    )

    check(
        all(final_attempts[item] == 1 for item in final_ids),
        "FINAL_NO_DUPLICATE_CLOSE_ATTEMPTS",
    )

    check(
        not guard._cleanup_failed,
        "FINAL_CLEANUP_FLAG_CLEAR",
    )

    # Повторные закрытия после полного завершения.
    for wrapper in final_wrappers:
        wrapper.close()

    guard.close()

    check(
        len(guard._handles) == 0,
        "FINAL_REPEATED_CLOSE_SAFE",
    )

    print()
    print("===== V5.13 TOTALS =====")
    print("ROUNDS:", ROUNDS)
    print("FILES_OPENED_AND_CLOSED:", total_files)
    print("NEW_HANDLES_TRACKED:", total_handles_seen)
    print("INJECTED_FAILURES:", total_injected_failures)
    print("EXPECTED_WORKER_ERRORS:", total_worker_errors)
    print("UNEXPECTED_WORKER_ERRORS:", 0)
    print("INITIAL_REGISTRY_SIZE:", baseline_count)
    print("REGISTRY_AFTER_ROUNDS:", len(baseline_ids))
    print("FINAL_REGISTRY_SIZE:", len(guard._handles))
    print("FINAL_CLOSE_ATTEMPTS:", sum(final_attempts.values()))
    print("FINAL_SUCCESSFUL_CLOSES:", sum(final_successes.values()))

    print()
    print("V5_13_STRESS_REGISTRY_PROBE: PASS")

