import ctypes
import importlib.util
import hashlib
import threading
import time
from pathlib import Path

source = Path(__file__).with_name(
    "native_handle_owner_lease_universal_v19_candidate.py"
)

spec = importlib.util.spec_from_file_location("v19_candidate", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
NativeHandleOwner = module.NativeHandleOwner

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

kernel32.CreateEventW.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p
]
kernel32.CreateEventW.restype = ctypes.c_void_p

kernel32.GetHandleInformation.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)
]
kernel32.GetHandleInformation.restype = ctypes.c_int

kernel32.SetEvent.argtypes = [ctypes.c_void_p]
kernel32.SetEvent.restype = ctypes.c_int

kernel32.WaitForSingleObject.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32
]
kernel32.WaitForSingleObject.restype = ctypes.c_uint32

kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = ctypes.c_int

WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
WAIT_FAILED = 0xFFFFFFFF

def win_error(label):
    code = ctypes.get_last_error()
    return OSError(code, f"{label}: {ctypes.FormatError(code)}")

def is_valid(handle):
    flags = ctypes.c_uint32()
    ctypes.set_last_error(0)
    result = kernel32.GetHandleInformation(handle, ctypes.byref(flags))
    return bool(result)

def create_event():
    ctypes.set_last_error(0)
    handle = kernel32.CreateEventW(None, 1, 0, None)
    if not handle:
        raise win_error("CreateEventW failed")
    return handle

def close_native(handle):
    ctypes.set_last_error(0)
    if not kernel32.CloseHandle(handle):
        raise win_error("CloseHandle failed")

def set_event(handle):
    ctypes.set_last_error(0)
    if not kernel32.SetEvent(handle):
        raise win_error("SetEvent failed")
    return True

def wait_event(handle):
    result = kernel32.WaitForSingleObject(handle, 0)
    if result == WAIT_OBJECT_0:
        return True
    if result == WAIT_TIMEOUT:
        return False
    if result == WAIT_FAILED:
        raise win_error("WaitForSingleObject failed")
    raise RuntimeError(f"Unexpected wait result: {result:#x}")

passed = 0
failed = 0

def check(name, fn):
    global passed, failed
    try:
        fn()
        passed += 1
        print("PASS:", name)
    except BaseException as exc:
        failed += 1
        print("FAIL:", name, type(exc).__name__, repr(exc))

def test_real_handle_rounds():
    rounds = 10

    for number in range(rounds):
        handle = create_event()
        callback_calls = []
        owner = None

        try:
            owner = NativeHandleOwner(
                handle,
                lambda h: (
                    callback_calls.append(h),
                    close_native(h)
                ),
                {
                    "set_event": set_event,
                    "wait_event": wait_event,
                    "is_valid": lambda h: is_valid(h),
                },
            )

            with owner.borrow() as lease:
                assert lease.invoke("is_valid") is True
                assert lease.invoke("wait_event") is False

                assert lease.invoke("set_event") is True
                assert lease.invoke("wait_event") is True
                assert lease.invoke("is_valid") is True

                assert owner.active_borrows == 1
                assert callback_calls == []

            assert owner.active_borrows == 0
            assert owner.close() is True
            assert len(callback_calls) == 1
            assert owner.closed is True

            assert is_valid(handle) is False

            try:
                lease.invoke("is_valid")
            except RuntimeError:
                pass
            else:
                raise AssertionError("Expired lease remained usable")

            assert owner.close() is False

        finally:
            # Do not retry CloseHandle after an ambiguous owner callback.
            # If owner never took ownership successfully, release our test handle.
            if owner is None:
                close_native(handle)

    print("  real HANDLE rounds:", rounds)
    print("  CreateEventW calls:", rounds)
    print("  SetEvent calls:", rounds)
    print("  owner CloseHandle callbacks:", rounds)

def test_close_waits_for_real_handle_lease():
    handle = create_event()
    callback_calls = []
    close_finished = threading.Event()
    errors = []

    owner = NativeHandleOwner(
        handle,
        lambda h: (
            callback_calls.append(h),
            close_native(h)
        ),
        {"is_valid": lambda h: is_valid(h)},
    )

    def closer():
        try:
            owner.close()
        except BaseException as exc:
            errors.append(exc)
        finally:
            close_finished.set()

    try:
        with owner.borrow() as lease:
            assert lease.invoke("is_valid") is True

            thread = threading.Thread(target=closer)
            thread.start()

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with owner._condition:
                    closing = owner._closing
                if closing:
                    break
                time.sleep(0.005)

            assert closing, "close did not enter closing state"
            assert not close_finished.is_set()
            assert is_valid(handle) is True
            assert callback_calls == []

        thread.join(3)
        assert not thread.is_alive()
        assert not errors, repr(errors)
        assert close_finished.is_set()
        assert callback_calls == [handle]
        assert is_valid(handle) is False
        assert owner.closed is True
        assert owner.active_borrows == 0

    except BaseException:
        # If the owner did not complete its close callback, clean up only
        # when the native handle is still valid and the owner is not closing.
        if not owner.closed and is_valid(handle):
            try:
                owner.close()
            except BaseException:
                pass
        raise

tests = [
    ("10 real Win32 Event HANDLE lifecycle rounds", test_real_handle_rounds),
    ("real HANDLE remains valid until active lease exits", test_close_waits_for_real_handle_lease),
]

print("===== V19 REAL WINDOWS HANDLE TESTS =====")
for name, fn in tests:
    check(name, fn)

print()
print(f"RESULT: {passed}/{len(tests)} PASS; {failed} FAIL")
print("V19_SHA256=" + hashlib.sha256(source.read_bytes()).hexdigest())

if failed:
    raise SystemExit(1)
