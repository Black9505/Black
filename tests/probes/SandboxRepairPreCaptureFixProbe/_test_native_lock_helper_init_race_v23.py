import importlib.util
import sys
import tempfile
import threading
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()

spec = importlib.util.spec_from_file_location(
    "native_lock_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

THREADS = 8

with tempfile.TemporaryDirectory() as temp:
    lock_path = Path(temp) / ".init-race.lock"
    lock_path.write_bytes(b"")

    barrier = threading.Barrier(THREADS)
    errors = []
    entries = []
    guard = threading.Lock()

    def worker(index):
        try:
            barrier.wait(timeout=10)

            with module.exclusive_native_lock(lock_path) as fd:
                size = Path(lock_path).stat().st_size

                with guard:
                    entries.append((index, size))

                if size != 1:
                    raise AssertionError(
                        f"Thread {index}: unexpected size {size}"
                    )

        except BaseException as exc:
            with guard:
                errors.append((index, repr(exc)))

    threads = [
        threading.Thread(target=worker, args=(i,))
        for i in range(THREADS)
    ]

    print("=== START 8 SIMULTANEOUS THREADS ===")

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(timeout=20)

    assert all(not thread.is_alive() for thread in threads), (
        "A worker thread did not finish"
    )

    print("THREADS COMPLETED:", len(entries))
    print("ERRORS:", errors)
    print("FINAL FILE SIZE:", lock_path.stat().st_size)
    print("FINAL FILE CONTENT:", repr(lock_path.read_bytes()))

    assert not errors
    assert len(entries) == THREADS
    assert all(size == 1 for _, size in entries)
    assert lock_path.read_bytes() == b"\0"

print("\nCONCURRENT INITIALIZATION TEST: PASSED")
