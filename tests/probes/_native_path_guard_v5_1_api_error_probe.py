import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_1_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_1_api_probe",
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

def make_guard():
    temp = tempfile.TemporaryDirectory(prefix="black_v51_api_")
    root = Path(temp.name)
    (root / "sample.txt").write_bytes(b"API_ERROR_TEST")
    guard = module.NativePathGuard(str(root))
    return temp, root, guard

# ---------------------------------------------------------
# Scenario 1: query_tag failure; final file handle must close.
# ---------------------------------------------------------
temp, root, guard = make_guard()
original_query_tag = module.query_tag
original_close = module.close_handle
seen = []

before_ids = [id(h) for h in guard._handles]

def fail_query_tag(handle):
    seen.append(handle)
    raise OSError("SIMULATED query_tag failure")

try:
    module.query_tag = fail_query_tag

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except OSError as exc:
        if "SIMULATED" not in str(exc):
            raise

    report(
        "QUERY_TAG_FAILURE_PROPAGATED",
        bool(seen)
    )
    report(
        "QUERY_TAG_HANDLE_CLOSED",
        bool(seen) and seen[0].value is None
    )
    report(
        "QUERY_TAG_HANDLE_REMOVED",
        [id(h) for h in guard._handles] == before_ids
    )
finally:
    module.query_tag = original_query_tag
    module.close_handle = original_close
    guard.close()
    temp.cleanup()

# ---------------------------------------------------------
# Scenario 2: query_standard failure; final handle must close.
# ---------------------------------------------------------
temp, root, guard = make_guard()
original_query_standard = module.query_standard
seen = []

before_ids = [id(h) for h in guard._handles]

def fail_query_standard(handle):
    seen.append(handle)
    raise OSError("SIMULATED query_standard failure")

try:
    module.query_standard = fail_query_standard

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except OSError as exc:
        if "SIMULATED" not in str(exc):
            raise

    report(
        "QUERY_STANDARD_FAILURE_PROPAGATED",
        bool(seen)
    )
    report(
        "QUERY_STANDARD_HANDLE_CLOSED",
        bool(seen) and seen[0].value is None
    )
    report(
        "QUERY_STANDARD_HANDLE_REMOVED",
        [id(h) for h in guard._handles] == before_ids
    )
finally:
    module.query_standard = original_query_standard
    module.close_handle = original_close
    guard.close()
    temp.cleanup()

# ---------------------------------------------------------
# Scenario 3: query failure + first close failure.
# Handle must remain tracked and close on retry.
# ---------------------------------------------------------
temp, root, guard = make_guard()
original_query_tag = module.query_tag
original_close = module.close_handle
seen = []
close_attempts = {"count": 0}

def capture_and_fail_query_tag(handle):
    seen.append(handle)
    raise OSError("SIMULATED query_tag failure")

def fail_first_close(handle):
    if seen and handle is seen[0] and close_attempts["count"] == 0:
        close_attempts["count"] += 1
        raise OSError("SIMULATED first CloseHandle failure")
    return original_close(handle)

try:
    module.query_tag = capture_and_fail_query_tag
    module.close_handle = fail_first_close

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except OSError as exc:
        if "SIMULATED" not in str(exc):
            raise

    tracked = bool(seen) and any(
        handle is seen[0] for handle in guard._handles
    )

    report("FAILED_CLOSE_HANDLE_RETAINED", tracked)
    report(
        "CLEANUP_FAILURE_STATE_SET",
        guard._cleanup_failed is True
    )
    report(
        "FAILED_HANDLE_STILL_OPEN",
        bool(seen) and seen[0].value is not None
    )
    report(
        "FIRST_CLOSE_FAILURE_INJECTED",
        close_attempts["count"] == 1
    )

    # Restore the real close function before retry.
    module.query_tag = original_query_tag
    module.close_handle = original_close

    guard.close()

    report(
        "CLEANUP_RETRY_CLOSED_HANDLE",
        bool(seen) and seen[0].value is None
    )
    report(
        "CLEANUP_RETRY_REMOVED_TRACKED_HANDLE",
        not any(h is seen[0] for h in guard._handles)
    )
    report("GUARD_CLOSED_AFTER_RETRY", guard._closed is True)
    report("CLEANUP_FAILURE_STATE_RESET", guard._cleanup_failed is False)

finally:
    module.query_tag = original_query_tag
    module.close_handle = original_close

    if not guard._closed:
        guard.close()

    temp.cleanup()

print("V5_1_API_ERROR_PROBE:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
