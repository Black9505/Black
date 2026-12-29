import importlib.util
import sys
import tempfile
import threading
import time
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()

spec = importlib.util.spec_from_file_location(
    "native_lock_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as temp:
    lock_path = Path(temp) / ".threads.lock"

    first_acquired = threading.Event()
    release_first = threading.Event()
    second_attempting = threading.Event()
    second_acquired = threading.Event()

    errors = []

    def first_worker():
        try:
            with module.exclusive_native_lock(lock_path):
                print("THREAD 1: LOCK ACQUIRED")
                first_acquired.set()

                if not release_first.wait(timeout=15):
                    raise TimeoutError("Thread 1 release timeout")

                print("THREAD 1: RELEASING LOCK")
        except BaseException as exc:
            errors.append(("thread1", repr(exc)))
            first_acquired.set()

    def second_worker():
        try:
            second_attempting.set()

            with module.exclusive_native_lock(lock_path):
                print("THREAD 2: LOCK ACQUIRED")
                second_acquired.set()
        except BaseException as exc:
            errors.append(("thread2", repr(exc)))
            second_acquired.set()

    thread1 = threading.Thread(target=first_worker, daemon=True)
    thread2 = threading.Thread(target=second_worker, daemon=True)

    try:
        print("=== START THREAD 1 ===")
        thread1.start()

        assert first_acquired.wait(timeout=10), (
            "Thread 1 did not acquire lock"
        )

        if errors:
            raise AssertionError(errors)

        print("\n=== START THREAD 2 ===")
        thread2.start()

        assert second_attempting.wait(timeout=5), (
            "Thread 2 did not start its lock attempt"
        )

        time.sleep(1)

        if second_acquired.is_set():
            raise AssertionError(
                "THREAD 2 ENTERED WHILE THREAD 1 HELD THE LOCK"
            )

        print("THREAD 2 BLOCKED: CONFIRMED")

        print("\n=== RELEASE THREAD 1 ===")
        release_first.set()

        thread1.join(timeout=10)
        thread2.join(timeout=15)

        assert not thread1.is_alive(), "Thread 1 did not finish"
        assert not thread2.is_alive(), "Thread 2 did not finish"

        if errors:
            raise AssertionError(errors)

        assert second_acquired.is_set(), (
            "Thread 2 did not acquire lock after release"
        )

        print("THREAD 2 ACQUIRED AFTER RELEASE: CONFIRMED")

    finally:
        release_first.set()
        thread1.join(timeout=3)
        thread2.join(timeout=3)

print("\nNATIVE HELPER THREAD TEST: PASSED")
