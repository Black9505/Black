import importlib.util
import tempfile
import threading
from collections import Counter
from pathlib import Path

CANDIDATE = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"{message}: PASS")

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_12_candidate",
    CANDIDATE,
)
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load candidate module")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(prefix="native_guard_v512_") as temp:
    project = Path(temp)

    for index in range(5):
        directory = project / f"nested_{index}" / "inner"
        directory.mkdir(parents=True)
        (directory / f"file_{index}.txt").write_text(
            f"V5.12 test file {index}",
            encoding="utf-8",
        )

    guard = module.NativePathGuard(project)

    wrappers = [
        guard.open_file(
            f"nested_{index}/inner/file_{index}.txt"
        )
        for index in range(5)
    ]

    tracked_handles = list(guard._handles)
    tracked_ids = [id(handle) for handle in tracked_handles]

    check(bool(tracked_handles), "HANDLES_REGISTERED")
    check(
        len(tracked_ids) == len(set(tracked_ids)),
        "TRACKED_HANDLES_UNIQUE",
    )

    # Выбираем последние три файловых HANDLE из трёх разных wrappers.
    targets = [
        wrappers[index]._owned_handles[-1]
        for index in (2, 3, 4)
    ]
    target_ids = {id(handle) for handle in targets}

    check(
        len(target_ids) == 3,
        "THREE_DISTINCT_FAILURE_TARGETS",
    )
    check(
        all(handle.value for handle in targets),
        "ALL_TARGET_HANDLES_ARE_OPEN",
    )
    check(
        target_ids.issubset(set(tracked_ids)),
        "ALL_TARGETS_REGISTERED",
    )

    real_close_handle = module.close_handle
    counter_lock = threading.Lock()

    attempts = Counter()
    successes = Counter()
    injected_failures = Counter()
    worker_errors = []
    expected_errors = []
    unexpected_errors = []

    def injected_close_handle(handle):
        handle_id = id(handle)

        with counter_lock:
            is_open = bool(handle.value)

            if is_open:
                attempts[handle_id] += 1

                if handle_id in target_ids and injected_failures[handle_id] == 0:
                    injected_failures[handle_id] += 1
                    raise RuntimeError(
                        f"V5_12_INJECTED_CLOSE_FAILURE_{handle_id}"
                    )

        result = real_close_handle(handle)

        with counter_lock:
            if is_open:
                successes[handle_id] += 1

        return result

    module.close_handle = injected_close_handle

    worker_count = 12
    barrier = threading.Barrier(worker_count)

    def worker(label, operation):
        try:
            barrier.wait(timeout=15)
            operation()
        except Exception as exc:
            message = f"{label}: {type(exc).__name__}: {exc}"
            with counter_lock:
                worker_errors.append(message)
                if "V5_12_INJECTED_CLOSE_FAILURE_" in str(exc):
                    expected_errors.append(message)
                else:
                    unexpected_errors.append(message)

    threads = []

    # Два wrapper вызываются конкурентно с Guard.close().
    for index in (0, 1):
        threads.append(
            threading.Thread(
                target=worker,
                args=(
                    f"wrapper_{index}",
                    wrappers[index].close,
                ),
                daemon=True,
            )
        )

    # Десять конкурентных вызовов закрытия общего Guard.
    for index in range(10):
        threads.append(
            threading.Thread(
                target=worker,
                args=(
                    f"guard_{index}",
                    guard.close,
                ),
                daemon=True,
            )
        )

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(timeout=30)

    alive = [thread.name for thread in threads if thread.is_alive()]

    check(not alive, "ALL_THREADS_COMPLETED")
    check(
        len(injected_failures) == 3
        and all(injected_failures[item] == 1 for item in target_ids),
        "THREE_FAILURES_INJECTED_EXACTLY_ONCE",
    )
    check(
        len(expected_errors) >= 1,
        "INJECTED_FAILURE_PROPAGATED",
    )
    check(
        not unexpected_errors,
        "NO_UNEXPECTED_WORKER_ERRORS",
    )

    # Повторный последовательный recovery после конкурентной фазы.
    recovery_errors = []

    for attempt in range(5):
        try:
            guard.close()
        except Exception as exc:
            recovery_errors.append(
                f"recovery_{attempt}: {type(exc).__name__}: {exc}"
            )

    check(
        not recovery_errors,
        "SEQUENTIAL_RECOVERY_COMPLETED",
    )
    check(
        guard._closed,
        "GUARD_CLOSED_AFTER_RECOVERY",
    )
    check(
        len(guard._handles) == 0,
        "REGISTRY_EMPTY_AFTER_RECOVERY",
    )
    check(
        all(not handle.value for handle in tracked_handles),
        "ALL_TRACKED_HANDLES_CLOSED",
    )

    for handle_id in target_ids:
        check(
            injected_failures[handle_id] == 1,
            f"TARGET_{handle_id}_FAILED_ONCE",
        )
        check(
            attempts[handle_id] == 2,
            f"TARGET_{handle_id}_ATTEMPTED_TWICE",
        )
        check(
            successes[handle_id] == 1,
            f"TARGET_{handle_id}_CLOSED_ONCE",
        )

    for handle in tracked_handles:
        handle_id = id(handle)
        check(
            successes[handle_id] == 1,
            f"HANDLE_{handle_id}_SUCCESSFUL_CLOSE_ONCE",
        )

    check(
        not guard._cleanup_failed,
        "CLEANUP_FLAG_CLEAR",
    )

    # Повторные close() после полного восстановления должны быть безопасны.
    for wrapper in wrappers:
        wrapper.close()

    guard.close()

    check(
        len(guard._handles) == 0,
        "REPEATED_CLOSE_PRESERVES_EMPTY_REGISTRY",
    )
    check(
        not guard._cleanup_failed,
        "REPEATED_CLOSE_PRESERVES_CLEANUP_STATE",
    )

    print()
    print("===== V5.12 COUNTERS =====")
    print("TRACKED_HANDLES:", len(tracked_handles))
    print("FAILURE_TARGETS:", len(target_ids))
    print("INJECTED_FAILURES:", sum(injected_failures.values()))
    print("EXPECTED_WORKER_ERRORS:", len(expected_errors))
    print("UNEXPECTED_WORKER_ERRORS:", len(unexpected_errors))
    print("TOTAL_ACTIVE_CLOSE_ATTEMPTS:", sum(attempts.values()))
    print("TOTAL_SUCCESSFUL_CLOSES:", sum(successes.values()))
    print("REGISTRY_AFTER_RECOVERY:", len(guard._handles))

    print()
    print("V5_12_MULTI_FAILURE_CONCURRENT_RECOVERY_PROBE: PASS")


