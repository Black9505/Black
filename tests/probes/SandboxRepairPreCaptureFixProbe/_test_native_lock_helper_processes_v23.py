import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()

spec = importlib.util.spec_from_file_location(
    "native_lock_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

if len(sys.argv) > 2 and sys.argv[2] == "worker":
    lock_path = Path(sys.argv[3])
    started = Path(sys.argv[4])
    acquired = Path(sys.argv[5])

    started.write_text("started", encoding="utf-8")

    with module.exclusive_native_lock(lock_path):
        acquired.write_text("acquired", encoding="utf-8")

    sys.exit(0)


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)

    lock_path = root / ".transaction.lock"
    renamed_path = root / ".transaction.lock.renamed"

    started = root / "worker.started"
    acquired = root / "worker.acquired"

    print("=== PARENT ACQUIRES LOCK ===")

    with module.exclusive_native_lock(lock_path) as fd:
        print("PARENT FD:", fd)
        print("LOCK SIZE:", os.fstat(fd).st_size)
        assert os.fstat(fd).st_size == 1

        print("\n=== START SECOND PROCESS ===")

        process = subprocess.Popen([
            sys.executable,
            str(Path(__file__).resolve()),
            str(candidate),
            "worker",
            str(lock_path),
            str(started),
            str(acquired),
        ])

        deadline = time.monotonic() + 10

        while not started.exists():
            if process.poll() is not None:
                raise AssertionError(
                    f"Worker exited early: {process.returncode}"
                )
            if time.monotonic() > deadline:
                process.kill()
                raise TimeoutError("Worker did not start")
            time.sleep(0.05)

        print("WORKER STARTED")

        time.sleep(1)

        assert not acquired.exists(), (
            "Worker acquired lock while parent still held it"
        )

        print("SECOND PROCESS BLOCKED: CONFIRMED")

        print("\n=== TEST DELETE SHARING ===")

        try:
            os.replace(lock_path, renamed_path)
        except PermissionError as exc:
            print("RENAME BLOCKED:", exc)
        else:
            raise AssertionError(
                "Lock path was renamed while native handle remained open"
            )

        assert lock_path.exists()
        assert not renamed_path.exists()

        print("DELETE SHARING PROTECTION: CONFIRMED")

    print("\n=== PARENT RELEASED LOCK ===")

    try:
        return_code = process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        raise AssertionError("Worker did not acquire/release lock in time")

    print("WORKER EXIT CODE:", return_code)

    assert return_code == 0
    assert acquired.exists(), "Worker never acquired lock"

    print("SECOND PROCESS ACQUIRED AFTER RELEASE: CONFIRMED")

    print("\n=== FINAL LOCK FILE ===")
    print("EXISTS:", lock_path.exists())
    print("SIZE:", lock_path.stat().st_size)

    assert lock_path.exists()
    assert lock_path.stat().st_size == 1

print("\nNATIVE HELPER MULTIPROCESS TEST: PASSED")
