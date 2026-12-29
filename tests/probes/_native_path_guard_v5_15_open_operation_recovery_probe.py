import hashlib
import importlib.util
import tempfile
from pathlib import Path

CANDIDATE = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_15_candidate.py"
)

candidate_hash_before = hashlib.sha256(
    CANDIDATE.read_bytes()
).hexdigest().upper()

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v515_open_operation_recovery",
    CANDIDATE
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

real_query_tag = module.query_tag
real_close_handle = module.close_handle

guard = None
temp = None
passed = False

try:
    print("===== OPEN OPERATION CLEANUP RECOVERY =====")

    temp = tempfile.TemporaryDirectory(
        prefix="black_v515_open_recovery_"
    )

    root = Path(temp.name)
    nested = root / "level1" / "level2"
    nested.mkdir(parents=True)

    target = nested / "sample.txt"
    target.write_bytes(b"V515_OPEN_OPERATION_RECOVERY")

    guard = module.NativePathGuard(str(root))

    root_handle = guard._handles[0]
    baseline_ids = {id(handle) for handle in guard._handles}

    query_state = {
        "calls": 0,
        "failed": False,
    }

    close_state = {
        "failed": False,
        "handle": None,
    }

    def fail_file_validation(handle):
        query_state["calls"] += 1

        # Two directory validations succeed.
        # The third call validates the opened file.
        if query_state["calls"] == 3:
            query_state["failed"] = True
            raise RuntimeError(
                "INJECTED_FILE_VALIDATION_FAILURE"
            )

        return real_query_tag(handle)

    def fail_first_cleanup(handle):
        if not close_state["failed"]:
            close_state["failed"] = True
            close_state["handle"] = handle

            raise OSError(
                "INJECTED_OPEN_OPERATION_CLEANUP_FAILURE"
            )

        return real_close_handle(handle)

    module.query_tag = fail_file_validation
    module.close_handle = fail_first_cleanup

    caught = None

    try:
        guard.open_file("level1/level2/sample.txt")
    except Exception as exc:
        caught = exc

    module.query_tag = real_query_tag
    module.close_handle = real_close_handle

    assert caught is not None, (
        "Expected open_file operation failure"
    )

    assert isinstance(caught, RuntimeError), (
        f"Unexpected exception type: {type(caught).__name__}"
    )

    assert "operation cleanup failed" in str(caught).lower(), (
        f"Unexpected error message: {caught!r}"
    )

    print("OPEN_FILE_FAILURE_PROPAGATED: PASS")
    print("FILE_VALIDATION_FAILURE_INJECTED:",
          query_state["failed"])
    print("CLEANUP_FAILURE_INJECTED:",
          close_state["failed"])

    assert query_state["calls"] == 3
    assert query_state["failed"] is True
    assert close_state["failed"] is True

    new_handles = [
        handle
        for handle in guard._handles
        if id(handle) not in baseline_ids
    ]

    assert len(new_handles) == 3, (
        f"Expected 3 operation handles, got {len(new_handles)}"
    )

    print("THREE_OPERATION_HANDLES_REGISTERED: PASS")

    assert close_state["handle"] is new_handles[-1], (
        "First cleanup attempt did not target the final file handle"
    )

    print("CLEANUP_STARTED_WITH_FILE_HANDLE: PASS")

    assert all(handle.value is not None for handle in new_handles), (
        "Unexpected handle closure after injected first cleanup failure"
    )

    print("UNFINISHED_OPERATION_HANDLES_RETAINED: PASS")

    assert all(
        any(entry is handle for entry in guard._handles)
        for handle in new_handles
    )

    print("ALL_OPERATION_HANDLES_REMAIN_IN_GUARD_REGISTRY: PASS")

    assert all(
        any(entry is handle
            for entry in guard._cleanup_pending_handles.values())
        for handle in new_handles
    )

    print("ALL_OPERATION_HANDLES_MARKED_PENDING: PASS")

    assert guard._cleanup_failed is True
    assert guard._closed is False
    assert root_handle.value is not None

    print("GUARD_STATE_REMAINS_RECOVERABLE: PASS")
    print("ROOT_HANDLE_NOT_CLOSED_BY_FAILED_OPERATION: PASS")

    # Recovery must work even though open_file did not return GuardedFile.
    guard.close()

    assert guard._closed is True
    assert guard._handles == []
    assert guard._cleanup_pending_handles == {}
    assert guard._cleanup_failed is False

    print("GUARD_CLOSE_RECOVERY: PASS")

    assert all(handle.value is None for handle in new_handles)
    assert root_handle.value is None

    print("ALL_OPERATION_HANDLES_CLOSED: PASS")
    print("ROOT_HANDLE_CLOSED: PASS")
    print("PENDING_REGISTRY_EMPTY: PASS")

    # Repeated close must remain harmless.
    guard.close()

    assert guard._closed is True
    assert guard._handles == []

    print("REPEATED_CLOSE_IDEMPOTENT: PASS")

    passed = True

finally:
    module.query_tag = real_query_tag
    module.close_handle = real_close_handle

    if guard is not None and not guard._closed:
        guard.close()

    if temp is not None:
        temp.cleanup()

candidate_hash_after = hashlib.sha256(
    CANDIDATE.read_bytes()
).hexdigest().upper()

assert candidate_hash_before == candidate_hash_after, (
    "Candidate changed during the test"
)

print("CANDIDATE SHA256:", candidate_hash_after)
print("CANDIDATE UNCHANGED: PASS")

if not passed:
    raise SystemExit(1)

print("\nV5.15 OPEN OPERATION RECOVERY PROBE: PASS")