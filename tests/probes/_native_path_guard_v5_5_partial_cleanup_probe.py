import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_5_partial_cleanup_probe",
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

temp = tempfile.TemporaryDirectory(prefix="black_v55_partial_cleanup_")
root = Path(temp.name)
(root / "sample.txt").write_bytes(b"V5_5_PARTIAL_CLEANUP")

guard = None
original_close = module.close_handle
attempts = {}

try:
    guard = module.NativePathGuard(str(root))

    original_handles = list(guard._handles)
    original_ids = {id(handle) for handle in original_handles}

    print("INITIAL_HANDLE_COUNT:", len(original_handles))

    if len(original_handles) < 3:
        raise AssertionError("Not enough handles for partial cleanup test")

    # Two handles will fail their first close attempt.
    failing_handles = [original_handles[1], original_handles[4]]
    failing_ids = {id(handle) for handle in failing_handles}

    def fail_selected_once(handle):
        key = id(handle)

        if key in failing_ids:
            attempts[key] = attempts.get(key, 0) + 1

            if attempts[key] == 1:
                raise OSError("SIMULATED_CLOSE_FAILURE")

        return original_close(handle)

    module.close_handle = fail_selected_once

    try:
        guard.close()
        report("PARTIAL_CLEANUP_FAILURE_PROPAGATED", False)
    except Exception as exc:
        report(
            "PARTIAL_CLEANUP_FAILURE_PROPAGATED",
            "cleanup" in str(exc).lower() or
            "close" in str(exc).lower() or
            isinstance(exc, OSError)
        )
        print("EXPECTED_CLEANUP_ERROR:", type(exc).__name__, str(exc))

    retained_ids = {
        id(handle) for handle in guard._handles
    }

    report(
        "ONLY_TWO_FAILED_HANDLES_RETAINED",
        retained_ids == failing_ids
    )

    report(
        "FAILED_HANDLES_REMAIN_OPEN",
        all(handle.value for handle in failing_handles)
    )

    successful_handles = [
        handle for handle in original_handles
        if id(handle) not in failing_ids
    ]

    report(
        "OTHER_FIVE_HANDLES_CLOSED",
        all(handle.value is None for handle in successful_handles)
    )

    report(
        "CLEANUP_FAILURE_FLAG_SET",
        guard._cleanup_failed is True
    )

    report(
        "GUARD_NOT_MARKED_CLOSED",
        guard._closed is False
    )

    # Guard must reject new work while cleanup is incomplete.
    try:
        guard.open_file("sample.txt")
        report("NEW_OPERATIONS_BLOCKED", False)
    except Exception:
        report("NEW_OPERATIONS_BLOCKED", True)

    # Restore the real close function and retry cleanup.
    module.close_handle = original_close
    guard.close()

    report(
        "RETRY_CLOSED_BOTH_RETAINED_HANDLES",
        all(handle.value is None for handle in failing_handles)
    )

    report(
        "RETRY_EMPTIED_HANDLE_REGISTRY",
        len(guard._handles) == 0
    )

    report("GUARD_CLOSED_AFTER_RETRY", guard._closed is True)
    report("CLEANUP_FLAG_RESET", guard._cleanup_failed is False)

    report(
        "BOTH_FAILURES_INJECTED_ONCE",
        len(attempts) == 2 and all(value == 1 for value in attempts.values())
    )

finally:
    module.close_handle = original_close

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("FINAL_CLEANUP_WARNING:", repr(exc))
            passed = False

    temp.cleanup()

print(
    "V5_5_PARTIAL_CLEANUP_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
