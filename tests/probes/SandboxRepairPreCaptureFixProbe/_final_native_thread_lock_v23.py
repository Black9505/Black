import importlib.util
import sys
import tempfile
import threading
import time
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "native_thread_lock_final",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    with tempfile.TemporaryDirectory(
        prefix="native_thread_lock_final_",
        dir=str(Path(candidate).parent),
    ) as temp:
        store = module.JournalStore(
            Path(temp) / "recovery",
            "thread_lock_final",
        )

        first_ready = threading.Event()
        release_first = threading.Event()
        second_started = threading.Event()
        second_acquired = threading.Event()
        errors = []

        def first_worker():
            try:
                with store._exclusive_transaction_lock():
                    first_ready.set()
                    if not release_first.wait(15):
                        raise TimeoutError("First thread release timeout")
            except Exception as exc:
                errors.append(("FIRST", type(exc).__name__, str(exc)))

        def second_worker():
            try:
                second_started.set()
                with store._exclusive_transaction_lock():
                    second_acquired.set()
            except Exception as exc:
                errors.append(("SECOND", type(exc).__name__, str(exc)))

        first = threading.Thread(target=first_worker)
        second = threading.Thread(target=second_worker)

        try:
            first.start()
            assert first_ready.wait(10), "First thread did not acquire lock"
            print("FIRST THREAD ACQUIRED: YES")

            second.start()
            assert second_started.wait(10), "Second thread did not start"
            print("SECOND THREAD STARTED: YES")

            early = second_acquired.wait(1)
            print("SECOND ACQUIRED BEFORE RELEASE:", early)
            assert not early, "Second thread entered critical section early"

            release_first.set()

            assert second_acquired.wait(10), (
                "Second thread did not acquire lock after release"
            )
            print("SECOND ACQUIRED AFTER RELEASE: YES")

            first.join(10)
            second.join(10)

            assert not first.is_alive()
            assert not second.is_alive()
            assert not errors, errors

            print("THREAD ERRORS:", errors)
            print("LOCK FILE SIZE:", (
                store.root / f".{store.transaction_id}.lock"
            ).stat().st_size)

        finally:
            release_first.set()
            first.join(5)
            second.join(5)

    print("FINAL NATIVE THREAD LOCK TEST: PASSED")


if __name__ == "__main__":
    main()
