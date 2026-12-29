import importlib.util
import threading
import time
import hashlib
from pathlib import Path

source = Path(__file__).with_name(
    "native_handle_owner_lease_universal_v21_candidate.py"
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

def test_nested_leases():
    owner = NativeHandleOwner(
        1234, lambda h: None,
        {"inspect": lambda h, value: (h, value)}
    )

    with owner.borrow() as outer:
        assert owner.active_borrows == 1
        assert outer.invoke("inspect", "outer-before") == (1234, "outer-before")

        with owner.borrow() as inner:
            assert owner.active_borrows == 2
            assert inner.invoke("inspect", "inner") == (1234, "inner")

        assert owner.active_borrows == 1
        assert outer.invoke("inspect", "outer-after") == (1234, "outer-after")

        try:
            inner.invoke("inspect", "expired")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Inner lease remained active")

    assert owner.active_borrows == 0
    assert owner.close() is True

def test_close_rejected_inside_borrow():
    owner = NativeHandleOwner(1234, lambda h: None)

    with owner.borrow():
        try:
            owner.close()
        except RuntimeError:
            pass
        else:
            raise AssertionError("close() accepted from active borrower")

        assert owner.closed is False
        assert owner.active_borrows == 1

    assert owner.close() is True

def test_competing_closers_from_callback():
    results = []
    owner_ref = {}

    def close_callback(handle):
        results.append(("callback", handle))
        results.append(("reentrant_close", owner_ref["owner"].close()))

    owner = NativeHandleOwner(1234, close_callback)
    owner_ref["owner"] = owner

    assert owner.close() is True
    assert results == [("callback", 1234), ("reentrant_close", False)]
    assert owner.closed is True
    assert owner.close() is False

def test_parallel_borrowers_and_competing_closers():
    rounds = 10

    for round_number in range(rounds):
        operation_count = []
        operation_lock = threading.Lock()
        callback_calls = []
        errors = []
        start = threading.Barrier(5)
        release_workers = threading.Event()
        close_started = threading.Event()
        close_results = []

        def adapter(handle, worker_id, index):
            with operation_lock:
                operation_count.append((worker_id, index))
            return handle

        owner = NativeHandleOwner(
            1234,
            lambda handle: callback_calls.append(handle),
            {"work": adapter}
        )

        def worker(worker_id):
            try:
                start.wait(timeout=3)
                with owner.borrow() as lease:
                    for index in range(20):
                        assert lease.invoke("work", worker_id, index) == 1234
                    release_workers.wait(timeout=4)
            except BaseException as exc:
                errors.append(("worker", worker_id, exc))

        workers = [
            threading.Thread(target=worker, args=(i,))
            for i in range(4)
        ]

        for thread in workers:
            thread.start()

        start.wait(timeout=3)

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if owner.active_borrows == 4:
                break
            time.sleep(0.005)

        assert owner.active_borrows == 4, "Not all borrowers became active"

        def closer():
            try:
                close_started.set()
                result = owner.close()
                close_results.append(result)
            except BaseException as exc:
                errors.append(("closer", exc))

        closers = [
            threading.Thread(target=closer)
            for _ in range(3)
        ]

        for thread in closers:
            thread.start()

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with owner._condition:
                closing = owner._closing
            if closing:
                break
            time.sleep(0.005)

        assert closing, "No closer entered closing state"
        assert owner.active_borrows == 4
        assert callback_calls == []

        try:
            with owner.borrow():
                raise AssertionError("New borrow accepted after closing began")
        except RuntimeError:
            pass

        release_workers.set()

        for thread in workers + closers:
            thread.join(timeout=5)
            assert not thread.is_alive(), "Thread did not finish"

        assert not errors, repr(errors)
        assert len(operation_count) == 80
        assert len(callback_calls) == 1
        assert callback_calls == [1234]
        assert close_results.count(True) == 1
        assert close_results.count(False) == 2
        assert owner.closed is True
        assert owner.active_borrows == 0

    print("  concurrency rounds:", rounds)
    print("  worker operations:", rounds * 4 * 20)
    print("  competing close calls:", rounds * 3)

tests = [
    ("nested leases and outer lease continuity", test_nested_leases),
    ("close rejected by active borrower", test_close_rejected_inside_borrow),
    ("reentrant close from callback", test_competing_closers_from_callback),
    ("10 rounds of concurrent borrowers and closers", test_parallel_borrowers_and_competing_closers),
]

print("===== V19 CONCURRENCY TESTS =====")
for name, fn in tests:
    check(name, fn)

print()
print(f"RESULT: {passed}/{len(tests)} PASS; {failed} FAIL")
print("V21_SHA256=" + hashlib.sha256(source.read_bytes()).hexdigest())

if failed:
    raise SystemExit(1)
