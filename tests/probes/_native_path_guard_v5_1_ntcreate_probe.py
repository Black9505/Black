import ctypes
import importlib.util
from pathlib import Path
from types import SimpleNamespace

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_1_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_1_ntcreate_probe",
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

FAILURE = ctypes.c_long(0xC0000022).value

def make_ntcreate(status, fake_handle=None):
    def fake_ntcreate(*args):
        if fake_handle is not None:
            output = ctypes.cast(
                args[0],
                ctypes.POINTER(module.HANDLE)
            )
            output[0] = module.HANDLE(fake_handle)
        return status
    return fake_ntcreate

original_ntcreate = module.nt.NtCreateFile
original_close = module.close_handle

try:
    # Scenario 1: failed NTSTATUS, no handle returned.
    sink = []
    owner = SimpleNamespace(_cleanup_failed=False)
    close_calls = []

    module.nt.NtCreateFile = make_ntcreate(FAILURE, None)

    def unexpected_close(handle):
        close_calls.append(handle)
        handle.value = None

    module.close_handle = unexpected_close

    try:
        module.nt_open_relative(
            module.HANDLE(1), "missing", 1, 1,
            handle_sink=sink, owner=owner
        )
        raised = False
    except RuntimeError as exc:
        raised = "NTSTATUS=0xC0000022" in str(exc)

    report("FAILED_STATUS_WITHOUT_HANDLE_REJECTED", raised)
    report("NO_HANDLE_REGISTERED", len(sink) == 0)
    report("NO_CLOSE_ATTEMPT_WITHOUT_HANDLE", len(close_calls) == 0)
    report("OWNER_STATE_UNCHANGED", owner._cleanup_failed is False)

    # Scenario 2: failed status, partial handle, successful cleanup.
    sink = []
    owner = SimpleNamespace(_cleanup_failed=False)
    close_calls = []

    module.nt.NtCreateFile = make_ntcreate(FAILURE, 0x1234)

    def successful_fake_close(handle):
        close_calls.append(handle.value)
        handle.value = None

    module.close_handle = successful_fake_close

    try:
        module.nt_open_relative(
            module.HANDLE(1), "partial", 1, 1,
            handle_sink=sink, owner=owner
        )
        raised = False
    except RuntimeError as exc:
        raised = "NTSTATUS=0xC0000022" in str(exc)

    report("PARTIAL_HANDLE_FAILURE_PROPAGATED", raised)
    report(
        "PARTIAL_HANDLE_CLOSED",
        close_calls == [0x1234]
    )
    report("CLOSED_PARTIAL_HANDLE_NOT_RETAINED", len(sink) == 0)
    report("OWNER_STATE_UNCHANGED_AFTER_CLEANUP", owner._cleanup_failed is False)

    # Scenario 3: partial handle; first close attempt fails.
    sink = []
    owner = SimpleNamespace(_cleanup_failed=False)
    close_attempts = []

    module.nt.NtCreateFile = make_ntcreate(FAILURE, 0x5678)

    def fail_once_then_close(handle):
        close_attempts.append(handle.value)
        if len(close_attempts) == 1:
            raise OSError("SIMULATED CloseHandle failure")
        handle.value = None

    module.close_handle = fail_once_then_close

    try:
        module.nt_open_relative(
            module.HANDLE(1), "partial_close_failure", 1, 1,
            handle_sink=sink, owner=owner
        )
        raised = False
    except RuntimeError as exc:
        raised = (
            "NTSTATUS=0xC0000022" in str(exc)
            and "cleanup failed" in str(exc)
        )

    report("PARTIAL_HANDLE_CLEANUP_FAILURE_PROPAGATED", raised)
    report(
        "PARTIAL_HANDLE_RETAINED",
        len(sink) == 1 and sink[0].value == 0x5678
    )
    report("OWNER_CLEANUP_FAILURE_SET", owner._cleanup_failed is True)
    report("FIRST_CLOSE_ATTEMPT_FAILED", len(close_attempts) == 1)

    # Retry using the same controlled close function.
    if sink:
        module.close_handle(sink[0])

    report(
        "PARTIAL_HANDLE_RETRY_CLOSED",
        len(sink) == 1 and sink[0].value is None
    )
    report("RETRY_ATTEMPT_COUNT", len(close_attempts) == 2)

finally:
    module.nt.NtCreateFile = original_ntcreate
    module.close_handle = original_close

print("V5_1_NTCREATE_PROBE:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
