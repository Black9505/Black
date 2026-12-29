import ctypes
import importlib.util
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "native_path_guard_v5_2_final_probe",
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

def create_real_file_handle(path):
    raw = module.k.CreateFileW(
        str(path),
        module.FILE_READ_ATTRIBUTES,
        module.FILE_SHARE_READ_WRITE,
        None,
        3,       # OPEN_EXISTING
        0x80,    # FILE_ATTRIBUTE_NORMAL
        None
    )

    if raw == module.INVALID_HANDLE_VALUE:
        raise OSError(
            ctypes.get_last_error(),
            "CreateFileW for test handle failed"
        )

    return module.HANDLE(raw)

def install_partial_failure(real_handle):
    def fake_ntcreate(*args):
        output = ctypes.cast(
            args[0],
            ctypes.POINTER(module.HANDLE)
        )
        output[0] = module.HANDLE(real_handle.value)
        return ctypes.c_long(0xC0000022).value

    module.nt.NtCreateFile = fake_ntcreate

# Preserve original functions.
original_ntcreate = module.nt.NtCreateFile
original_close = module.close_handle

temp = tempfile.TemporaryDirectory(prefix="black_v52_final_")
root = Path(temp.name)
sample = root / "sample.txt"
sample.write_bytes(b"V52_FINAL_HANDLE_TEST")

guard = None
dummy = None

try:
    guard = module.NativePathGuard(str(root))
    dummy = create_real_file_handle(sample)

    # Scenario 1: partial handle, successful cleanup.
    install_partial_failure(dummy)

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except RuntimeError as exc:
        report(
            "FINAL_OPEN_FAILURE_PROPAGATED",
            "NTSTATUS=0xC0000022" in str(exc)
        )

    report(
        "FINAL_PARTIAL_HANDLE_CLOSED",
        dummy.value is None
    )
    report(
        "FINAL_PARTIAL_HANDLE_NOT_REGISTERED_AFTER_CLOSE",
        not any(h is dummy for h in guard._handles)
    )
    report(
        "GUARD_CLEANUP_STATE_UNCHANGED",
        guard._cleanup_failed is False
    )

    # Scenario 2: partial handle, first close fails.
    dummy = create_real_file_handle(sample)
    install_partial_failure(dummy)

    close_attempts = {"count": 0}

    def fail_first_dummy_close(handle):
        if handle.value == dummy.value and close_attempts["count"] == 0:
            close_attempts["count"] += 1
            raise OSError("SIMULATED first CloseHandle failure")
        return original_close(handle)

    module.close_handle = fail_first_dummy_close

    try:
        guard.open_file("sample.txt")
        raise AssertionError("open_file unexpectedly succeeded")
    except RuntimeError as exc:
        report(
            "FINAL_CLEANUP_FAILURE_PROPAGATED",
            "cleanup failed" in str(exc)
        )

    report(
        "FINAL_HANDLE_RETAINED_IN_GUARD",
        any(h is dummy for h in guard._handles)
    )
    report(
        "FINAL_CLEANUP_FAILURE_FLAG_SET",
        guard._cleanup_failed is True
    )
    report(
        "FINAL_HANDLE_STILL_OPEN",
        dummy.value is not None
    )
    report(
        "FIRST_CLOSE_FAILURE_INJECTED",
        close_attempts["count"] == 1
    )

    # Restore actual NtCreateFile and CloseHandle wrapper.
    module.nt.NtCreateFile = original_ntcreate
    module.close_handle = original_close

    # Retry through NativePathGuard.close().
    guard.close()

    report(
        "GUARD_RETRY_CLOSED_FINAL_HANDLE",
        dummy.value is None
    )
    report(
        "GUARD_RETRY_REMOVED_FINAL_HANDLE",
        not any(h is dummy for h in guard._handles)
    )
    report("GUARD_CLOSED_AFTER_RETRY", guard._closed is True)
    report(
        "GUARD_CLEANUP_FLAG_RESET",
        guard._cleanup_failed is False
    )

finally:
    module.nt.NtCreateFile = original_ntcreate
    module.close_handle = original_close

    if dummy is not None and dummy.value:
        try:
            original_close(dummy)
        except Exception as exc:
            print("WARNING: dummy handle cleanup failed:", repr(exc))

    if guard is not None and not guard._closed:
        try:
            guard.close()
        except Exception as exc:
            print("WARNING: guard cleanup failed:", repr(exc))

    temp.cleanup()

print("V5_2_FINAL_HANDLE_PROBE:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
