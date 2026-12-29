import importlib.util
import threading
import time
import hashlib
from pathlib import Path

source = Path(__file__).with_name(
    "native_handle_owner_lease_universal_v19_candidate.py"
)

spec = importlib.util.spec_from_file_location("v19_candidate", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

NativeHandleOwner = module.NativeHandleOwner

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

def test_valid_operation():
    calls = []
    owner = NativeHandleOwner(
        1234,
        lambda handle: calls.append(("close", handle)),
        {"inspect": lambda handle, value: (handle, value)}
    )
    with owner.borrow() as lease:
        assert lease.invoke("inspect", "test") == (1234, "test")
        assert owner.active_borrows == 1
    assert owner.active_borrows == 0
    assert owner.close() is True
    assert calls == [("close", 1234)]

def test_unknown_operation_rejected():
    owner = NativeHandleOwner(1234, lambda handle: None, {})
    with owner.borrow() as lease:
        try:
            lease.invoke("missing")
        except KeyError:
            pass
        else:
            raise AssertionError("Unknown operation was accepted")
    owner.close()

def test_lease_invalid_after_context():
    owner = NativeHandleOwner(
        1234, lambda handle: None,
        {"inspect": lambda handle: handle}
    )
    with owner.borrow() as lease:
        assert lease.invoke("inspect") == 1234

    try:
        lease.invoke("inspect")
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expired lease remained usable")
    owner.close()

def test_cross_thread_use_rejected():
    owner = NativeHandleOwner(
        1234, lambda handle: None,
        {"inspect": lambda handle: handle}
    )
    errors = []
    with owner.borrow() as lease:
        def worker():
            try:
                lease.invoke("inspect")
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(3)
        assert not thread.is_alive()
        assert len(errors) == 1
        assert isinstance(errors[0], RuntimeError)
    owner.close()

def test_adapter_exception_cleanup():
    marker = RuntimeError("adapter failure")
    owner = NativeHandleOwner(
        1234, lambda handle: None,
        {"fail": lambda handle: (_ for _ in ()).throw(marker)}
    )
    try:
        with owner.borrow() as lease:
            lease.invoke("fail")
    except RuntimeError as exc:
        assert exc is marker
    else:
        raise AssertionError("Adapter exception was not propagated")

    assert owner.active_borrows == 0
    assert owner.close() is True

def test_close_waits_for_lease():
    callback_calls = []
    callback_started = threading.Event()
    close_finished = threading.Event()
    errors = []

    owner = NativeHandleOwner(
        1234,
        lambda handle: callback_calls.append(handle),
        {"inspect": lambda handle: handle}
    )

    def closer():
        try:
            callback_started.set()
            owner.close()
        except BaseException as exc:
            errors.append(exc)
        finally:
            close_finished.set()

    with owner.borrow() as lease:
        assert lease.invoke("inspect") == 1234

        thread = threading.Thread(target=closer)
        thread.start()

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with owner._condition:
                closing = owner._closing
            if closing:
                break
            time.sleep(0.01)

        assert closing, "close() did not enter closing state"
        assert not close_finished.is_set(), "close() did not wait for active lease"
        assert callback_calls == []

        try:
            with owner.borrow():
                raise AssertionError("New borrow was accepted during close")
        except RuntimeError:
            pass

    thread.join(3)
    assert not thread.is_alive(), "close thread did not finish"
    assert not errors, repr(errors)
    assert close_finished.is_set()
    assert callback_calls == [1234]
    assert owner.closed is True
    assert owner.active_borrows == 0

def test_close_idempotent():
    calls = []
    owner = NativeHandleOwner(1234, lambda handle: calls.append(handle))
    assert owner.close() is True
    assert owner.close() is False
    assert calls == [1234]

def test_constructor_rejects_invalid_registry():
    try:
        NativeHandleOwner(1234, lambda handle: None, {"bad": 42})
    except TypeError:
        pass
    else:
        raise AssertionError("Non-callable adapter was accepted")

    try:
        NativeHandleOwner(1234, lambda handle: None, {"": lambda h: h})
    except ValueError:
        pass
    else:
        raise AssertionError("Empty operation name was accepted")

tests = [
    ("registered adapter receives HANDLE and arguments", test_valid_operation),
    ("unknown operation rejected", test_unknown_operation_rejected),
    ("lease invalid after context", test_lease_invalid_after_context),
    ("cross-thread lease use rejected", test_cross_thread_use_rejected),
    ("adapter exception preserves borrow cleanup", test_adapter_exception_cleanup),
    ("close waits for active lease; new borrow rejected", test_close_waits_for_lease),
    ("close remains idempotent", test_close_idempotent),
    ("invalid operation registry rejected", test_constructor_rejects_invalid_registry),
]

print("===== V19 BASIC FUNCTIONAL TESTS =====")
for name, fn in tests:
    check(name, fn)

print()
print(f"RESULT: {passed}/{len(tests)} PASS; {failed} FAIL")
print("V19_SHA256=" + hashlib.sha256(source.read_bytes()).hexdigest())

if failed:
    raise SystemExit(1)
