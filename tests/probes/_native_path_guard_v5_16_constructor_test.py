import hashlib
import importlib.util
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_16_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v515_test_module",
    candidate
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

original_kernel = module.k
original_validate = module.NativePathGuard._validate_directory


class FakeKernel:
    def __init__(self, fail_first_close):
        self.fail_first_close = fail_first_close
        self.close_calls = []

    def CreateFileW(self, *args):
        return 0x1234

    def CloseHandle(self, handle):
        value = handle.value
        self.close_calls.append(value)

        if self.fail_first_close and len(self.close_calls) == 1:
            return 0

        return 1


def force_initialization_failure(error):
    def replacement(self, handle, label):
        raise error

    module.NativePathGuard._validate_directory = replacement


def test_successful_cleanup():
    print("\n===== TEST 1: INITIALIZATION ERROR, CLEANUP SUCCESS =====")

    fake = FakeKernel(fail_first_close=False)
    module.k = fake

    initialization_error = ValueError(
        "INJECTED_INITIALIZATION_FAILURE"
    )

    force_initialization_failure(initialization_error)

    caught = None

    try:
        module.NativePathGuard(r"C:\\")
    except Exception as exc:
        caught = exc
    finally:
        module.NativePathGuard._validate_directory = original_validate

    assert caught is initialization_error, (
        "Original initialization error was not preserved"
    )

    assert fake.close_calls == [0x1234], (
        f"Unexpected CloseHandle calls: {fake.close_calls}"
    )

    print("Original exception preserved: PASS")
    print("HANDLE cleanup attempted once: PASS")
    print("No unnecessary initialization wrapper: PASS")


def test_failed_cleanup_and_recovery():
    print("\n===== TEST 2: INITIALIZATION ERROR, CLEANUP FAILURE =====")

    fake = FakeKernel(fail_first_close=True)
    module.k = fake

    initialization_error = ValueError(
        "INJECTED_INITIALIZATION_FAILURE"
    )

    force_initialization_failure(initialization_error)

    caught = None

    try:
        module.NativePathGuard(r"C:\\")
    except Exception as exc:
        caught = exc
    finally:
        module.NativePathGuard._validate_directory = original_validate

    assert isinstance(
        caught,
        module.NativePathGuardInitializationError
    ), f"Unexpected exception type: {type(caught).__name__}"

    assert caught.initialization_error is initialization_error
    assert caught.__cause__ is initialization_error
    assert caught.cleanup_error is not None

    guard = caught.guard

    assert guard is not None
    assert guard._cleanup_failed is True
    assert len(guard._handles) == 1
    assert len(guard._cleanup_pending_handles) == 1

    print("Dedicated initialization exception: PASS")
    print("Original initialization error retained: PASS")
    print("Cleanup error retained: PASS")
    print("Guard reference retained: PASS")
    print("Failed HANDLE retained in registry: PASS")
    print("Cleanup-pending state active: PASS")

    # Retry cleanup through the object preserved in the exception.
    guard.close()

    assert guard._closed is True
    assert guard._handles == []
    assert guard._cleanup_pending_handles == {}
    assert guard._cleanup_failed is False

    assert fake.close_calls == [0x1234, 0x1234], (
        f"Unexpected close sequence: {fake.close_calls}"
    )

    print("Retry cleanup: PASS")
    print("HANDLE registry empty: PASS")
    print("Pending registry empty: PASS")
    print("Cleanup state reset: PASS")
    print("HANDLE closed exactly once successfully: PASS")

    # Repeated close must be harmless.
    guard.close()

    assert fake.close_calls == [0x1234, 0x1234]

    print("Repeated close is idempotent: PASS")


try:
    test_successful_cleanup()
    test_failed_cleanup_and_recovery()

    print("\nV5.15 CONSTRUCTOR RECOVERY TESTS: PASS")

finally:
    module.NativePathGuard._validate_directory = original_validate
    module.k = original_kernel

print("\nCANDIDATE SHA256:")
print(hashlib.sha256(candidate.read_bytes()).hexdigest().upper())
