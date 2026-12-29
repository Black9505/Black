import hashlib
import importlib.util
import threading
import tempfile
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
source = root / "tests" / "_native_path_guard_v3_candidate.py"

if not source.is_file():
    raise SystemExit("V3_SOURCE_MISSING")

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v3_under_test",
    source
)
if spec is None or spec.loader is None:
    raise SystemExit("MODULE_SPEC_FAILED")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("V3_MODULE_IMPORT: PASS")
print("V3_SHA256:", hashlib.sha256(source.read_bytes()).hexdigest())

tests_root = root / "tests"

with tempfile.TemporaryDirectory(
    prefix="_v3_concurrency_",
    dir=str(tests_root)
) as temp_name:

    workspace = Path(temp_name)
    sample = workspace / "sample.txt"
    sample.write_bytes(b"V3_CONCURRENCY_PROBE")

    # ---------------------------------------------------------
    # TEST 1: GuardedFile.close vs NativePathGuard.close
    # ---------------------------------------------------------

    race_cycles = 40
    race_passed = 0

    for cycle in range(race_cycles):
        guard = module.NativePathGuard(str(workspace))
        guarded = guard.open_file("sample.txt")
        shared_handle = guarded.handle

        barrier = threading.Barrier(3)
        errors = []
        real_close_handle = module.close_handle
        actual_file_closes = []

        def tracked_close(handle):
            if handle is shared_handle and handle.value:
                actual_file_closes.append(handle.value)
            return real_close_handle(handle)

        module.close_handle = tracked_close

        def close_guarded_file():
            try:
                barrier.wait(timeout=5)
                guarded.close()
            except Exception as exc:
                errors.append(("GuardedFile.close", repr(exc)))

        def close_parent_guard():
            try:
                barrier.wait(timeout=5)
                guard.close()
            except Exception as exc:
                errors.append(("NativePathGuard.close", repr(exc)))

        thread_a = threading.Thread(target=close_guarded_file)
        thread_b = threading.Thread(target=close_parent_guard)

        try:
            thread_a.start()
            thread_b.start()

            barrier.wait(timeout=5)

            thread_a.join(timeout=10)
            thread_b.join(timeout=10)

            if thread_a.is_alive() or thread_b.is_alive():
                raise RuntimeError(
                    f"THREAD_TIMEOUT at cycle {cycle}"
                )

            if errors:
                raise RuntimeError(
                    f"THREAD_ERRORS at cycle {cycle}: {errors}"
                )

            if shared_handle.value:
                raise RuntimeError(
                    f"FILE_HANDLE_STILL_OPEN at cycle {cycle}"
                )

            if len(actual_file_closes) != 1:
                raise RuntimeError(
                    f"FILE_HANDLE_CLOSE_COUNT={len(actual_file_closes)} "
                    f"at cycle {cycle}"
                )

            if not guard._closed:
                raise RuntimeError(
                    f"PARENT_GUARD_NOT_CLOSED at cycle {cycle}"
                )

            if guard._handles:
                raise RuntimeError(
                    f"HANDLES_REMAIN at cycle {cycle}"
                )

            race_passed += 1

        finally:
            module.close_handle = real_close_handle

            if thread_a.is_alive():
                thread_a.join(timeout=10)
            if thread_b.is_alive():
                thread_b.join(timeout=10)

            if not guard._closed:
                guard.close()

    print(f"CONCURRENT_CLOSE_CYCLES: {race_passed}/{race_cycles}")
    if race_passed != race_cycles:
        raise SystemExit("CONCURRENT_CLOSE_STRESS: FAIL")

    print("SHARED_LOCK_SERIALIZATION: PASS")
    print("NO_DOUBLE_CLOSE: PASS")
    print("NO_THREAD_EXCEPTIONS: PASS")
    print("ALL_RACE_HANDLES_RELEASED: PASS")

    # ---------------------------------------------------------
    # TEST 2: failed close retains handle and supports retry
    # ---------------------------------------------------------

    retry_guard = module.NativePathGuard(str(workspace))
    retry_file = retry_guard.open_file("sample.txt")
    selected_handle = retry_file.handle

    real_close_handle = module.close_handle
    fail_once = [True]

    def fail_one_close(handle):
        if handle is selected_handle and handle.value and fail_once[0]:
            fail_once[0] = False
            raise OSError("SIMULATED_CLOSE_FAILURE")
        return real_close_handle(handle)

    first_close_failed = False

    module.close_handle = fail_one_close

    try:
        try:
            retry_guard.close()
        except RuntimeError as exc:
            if "Handle cleanup failed" not in str(exc):
                raise
            first_close_failed = True
    finally:
        module.close_handle = real_close_handle

    if not first_close_failed:
        raise SystemExit("SIMULATED_FAILURE_NOT_PROPAGATED")

    print("SIMULATED_CLOSE_FAILURE: PASS")

    if not retry_guard._cleanup_failed:
        raise SystemExit("CLEANUP_FAILED_FLAG_NOT_SET")

    if retry_guard._closed:
        raise SystemExit("GUARD_MARKED_CLOSED_AFTER_FAILED_CLEANUP")

    if not selected_handle.value:
        raise SystemExit("FAILED_HANDLE_WAS_NOT_RETAINED")

    if not any(h is selected_handle for h in retry_guard._handles):
        raise SystemExit("FAILED_HANDLE_MISSING_FROM_RETRY_LIST")

    print("FAILED_HANDLE_RETAINED: PASS")
    print("CLEANUP_FAILURE_STATE: PASS")

    retry_guard.close()

    if not retry_guard._closed:
        raise SystemExit("RETRY_DID_NOT_CLOSE_GUARD")

    if retry_guard._cleanup_failed:
        raise SystemExit("CLEANUP_FAILURE_FLAG_NOT_CLEARED")

    if retry_guard._handles:
        raise SystemExit("HANDLES_REMAIN_AFTER_RETRY")

    if selected_handle.value:
        raise SystemExit("SELECTED_HANDLE_STILL_OPEN_AFTER_RETRY")

    print("CLEANUP_RETRY: PASS")
    print("RETAINED_HANDLE_RELEASED: PASS")
    print("CLEANUP_STATE_RESET: PASS")

print("TEMPORARY_TEST_DATA_CLEANED: PASS")
print("NATIVE_PATH_GUARD_V3_CONCURRENCY_PROBE: PASS")
