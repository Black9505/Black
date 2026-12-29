import ctypes
import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_2_corrected_probe",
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

def create_seed_handle(path):
    raw = module.k.CreateFileW(
        str(path),
        module.FILE_READ_ATTRIBUTES,
        module.FILE_SHARE_READ_WRITE,
        None,
        3,
        0x80,
        None
    )
    if raw == module.INVALID_HANDLE_VALUE:
        raise OSError(ctypes.get_last_error(), "CreateFileW failed")
    return module.HANDLE(raw)

def install_partial_failure(seed):
    def fake_ntcreate(*args):
        output = ctypes.cast(
            args[0],
            ctypes.POINTER(module.HANDLE)
        )
        output[0] = module.HANDLE(seed.value)
        return ctypes.c_long(0xC0000022).value

    module.nt.NtCreateFile = fake_ntcreate

original_ntcreate = module.nt.NtCreateFile
original_close = module.close_handle

temp = tempfile.TemporaryDirectory(prefix="black_v52_corrected_")
root = Path(temp.name)
sample = root / "sample.txt"
sample.write_bytes(b"V52_CORRECTED_HANDLE_TEST")

guard = None
seed = None
captured = []

try:
    guard = module.NativePathGuard(str(root))

    # Scenario 1: partial handle, successful close.
    seed = create_seed_handle(sample)
    install_partial_failure(seed)

    def capture_successful_close(handle):
        captured.append(handle)
        return original_close(handle)

    module.close_handle = capture_successful_close

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except RuntimeError as exc:
        report(
            "FINAL_OPEN_FAILURE_PROPAGATED",
            "NTSTATUS=0xC0000022" in str(exc)
        )

    report("ACTUAL_RETURN_HANDLE_CAPTURED", len(captured) == 1)
    report(
        "ACTUAL_RETURN_HANDLE_CLOSED",
        len(captured) == 1 and captured[0].value is None
    )
    report(
        "CLOSED_HANDLE_NOT_REGISTERED",
        len(captured) == 1 and
        not any(h is captured[0] for h in guard._handles)
    )
    report(
        "CLEANUP_STATE_UNCHANGED",
        guard._cleanup_failed is False
    )

    # The seed is only a second Python wrapper around the same OS handle.
    # Do not close it again.
    seed.value = None

    # Scenario 2: first close fails; Guard.close retries.
    seed = create_seed_handle(sample)
    captured = []
    install_partial_failure(seed)
    attempts = {"count": 0}

    def fail_first_close(handle):
        captured.append(handle)
        if attempts["count"] == 0:
            attempts["count"] += 1
            raise OSError("SIMULATED first CloseHandle failure")
        return original_close(handle)

    module.close_handle = fail_first_close

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except RuntimeError as exc:
        report(
            "CLEANUP_FAILURE_PROPAGATED",
            "cleanup failed" in str(exc)
        )

    actual = captured[0] if captured else None

    report("ACTUAL_HANDLE_CAPTURED", actual is not None)
    report(
        "ACTUAL_HANDLE_RETAINED",
        actual is not None and
        any(h is actual for h in guard._handles)
    )
    report(
        "CLEANUP_FAILURE_FLAG_SET",
        guard._cleanup_failed is True
    )
    report(
        "ACTUAL_HANDLE_STILL_OPEN",
        actual is not None and actual.value is not None
    )
    report("FIRST_CLOSE_FAILURE_INJECTED", attempts["count"] == 1)

    module.nt.NtCreateFile = original_ntcreate
    module.close_handle = original_close

    guard.close()

    report(
        "GUARD_RETRY_CLOSED_ACTUAL_HANDLE",
        actual is not None and actual.value is None
    )
    report(
        "GUARD_RETRY_REMOVED_ACTUAL_HANDLE",
        actual is not None and
        not any(h is actual for h in guard._handles)
    )
    report("GUARD_CLOSED_AFTER_RETRY", guard._closed is True)
    report(
        "CLEANUP_FLAG_RESET",
        guard._cleanup_failed is False
    )

    # The seed aliases the OS handle now closed through `actual`.
    seed.value = None

finally:
    module.nt.NtCreateFile = original_ntcreate
    module.close_handle = original_close

    # Clean up the actual returned handle, if still open.
    for handle in captured:
        if handle.value:
            try:
                original_close(handle)
            except Exception as exc:
                print("WARNING: captured handle cleanup:", repr(exc))

    if seed is not None:
        # Avoid closing an OS handle through a stale alias.
        seed.value = None

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("WARNING: guard cleanup:", repr(exc))

    temp.cleanup()

print(
    "V5_2_FINAL_HANDLE_CORRECTED_PROBE:",
    "PASS" if passed else "FAIL"
)

if not passed:
    raise SystemExit(1)
