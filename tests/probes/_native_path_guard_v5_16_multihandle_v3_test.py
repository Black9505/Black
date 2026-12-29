import importlib.util
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_16_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v515_multihandle_v3",
    candidate
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

original_kernel = module.k
original_validate = module.NativePathGuard._validate_directory
original_open_relative = module.nt_open_relative


class FakeKernel:
    def __init__(self):
        self.close_calls = []
        self.successful_closes = []
        self.failed = False

    def CreateFileW(self, *args):
        return 0x1234

    def CloseHandle(self, handle):
        value = handle.value
        self.close_calls.append(value)

        if not self.failed:
            self.failed = True
            return 0

        self.successful_closes.append(value)
        return 1


fake = FakeKernel()
module.k = fake

created_handles = iter((0x2001, 0x2002))


def fake_nt_open_relative(
    parent,
    name,
    access,
    options,
    handle_sink=None,
    owner=None
):
    return module.HANDLE(next(created_handles))


def selective_validation(self, handle, label):
    if label == "beta":
        raise ValueError("INJECTED_DEEP_INITIALIZATION_FAILURE")


module.nt_open_relative = fake_nt_open_relative
module.NativePathGuard._validate_directory = selective_validation

try:
    caught = None

    try:
        module.NativePathGuard(r"C:\alpha\beta")
    except Exception as exc:
        caught = exc

    assert isinstance(
        caught,
        module.NativePathGuardInitializationError
    ), f"Unexpected exception: {type(caught).__name__}"

    assert isinstance(caught.initialization_error, ValueError)
    assert "INJECTED_DEEP_INITIALIZATION_FAILURE" in str(
        caught.initialization_error
    )

    guard = caught.guard

    assert guard is not None
    assert fake.close_calls == [
        0x2002,
        0x2001,
        0x1234
    ], fake.close_calls

    assert len(guard._handles) == 1
    assert guard._handles[0].value == 0x2002

    assert len(guard._cleanup_pending_handles) == 1
    assert guard._cleanup_failed is True

    assert set(fake.successful_closes) == {0x2001, 0x1234}

    print("Deep initialization failure preserved: PASS")
    print("Three HANDLE objects created: PASS")
    print("Reverse cleanup order: PASS")
    print("Only failed child HANDLE retained: PASS")
    print("Other HANDLE objects closed: PASS")
    print("Pending registry contains failed HANDLE: PASS")

    # FakeKernel remains installed during retry.
    guard.close()

    assert guard._closed is True
    assert guard._handles == []
    assert guard._cleanup_pending_handles == {}
    assert guard._cleanup_failed is False

    assert fake.close_calls == [
        0x2002,
        0x2001,
        0x1234,
        0x2002
    ], fake.close_calls

    assert len(fake.successful_closes) == 3
    assert len(set(fake.successful_closes)) == 3

    print("Retry cleanup: PASS")
    print("All three HANDLE objects closed successfully: PASS")
    print("No duplicate successful closes: PASS")
    print("Pending registry empty: PASS")
    print("Guard closed: PASS")

    guard.close()
    assert len(fake.close_calls) == 4

    print("Repeated close idempotent: PASS")
    print("\nV5.15 MULTI-HANDLE CONSTRUCTOR TEST: PASS")

finally:
    module.k = original_kernel
    module.NativePathGuard._validate_directory = original_validate
    module.nt_open_relative = original_open_relative
