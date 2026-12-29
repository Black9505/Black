import importlib.util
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

if len(sys.argv) > 2:
    mode = sys.argv[2]
    lock_path = Path(sys.argv[3])

    if mode == "holder":
        ready = Path(sys.argv[4])

        with module.exclusive_native_lock(lock_path):
            ready.write_text("locked", encoding="utf-8")
            time.sleep(120)

        sys.exit(0)

    if mode == "contender":
        acquired = Path(sys.argv[4])

        with module.exclusive_native_lock(lock_path):
            acquired.write_text("acquired", encoding="utf-8")

        sys.exit(0)

    raise SystemExit("Unknown worker mode")


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)

    lock_path = root / ".crash.lock"
    ready = root / "holder.ready"
    acquired = root / "contender.acquired"

    holder = None
    contender = None

    try:
        print("=== START LOCK HOLDER ===")

        holder = subprocess.Popen([
            sys.executable,
            str(Path(__file__).resolve()),
            str(candidate),
            "holder",
            str(lock_path),
            str(ready),
        ])

        deadline = time.monotonic() + 10

        while not ready.exists():
            if holder.poll() is not None:
                raise AssertionError(
                    f"Holder exited early: {holder.returncode}"
                )
            if time.monotonic() > deadline:
                raise TimeoutError("Holder did not acquire lock")
            time.sleep(0.05)

        print("HOLDER ACQUIRED LOCK")

        print("\n=== START CONTENDER ===")

        contender = subprocess.Popen([
            sys.executable,
            str(Path(__file__).resolve()),
            str(candidate),
            "contender",
            str(lock_path),
            str(acquired),
        ])

        time.sleep(1)

        assert not acquired.exists(), (
            "Contender acquired lock while holder was alive"
        )

        print("CONTENDER BLOCKED: CONFIRMED")

        print("\n=== FORCE TERMINATE HOLDER ===")

        holder.terminate()
        holder_code = holder.wait(timeout=10)

        print("HOLDER EXIT CODE:", holder_code)

        assert holder_code != 0, (
            "Holder was expected to be forcibly terminated"
        )

        print("HOLDER TERMINATED WITHOUT NORMAL CLEANUP")

        print("\n=== WAIT FOR CONTENDER ===")

        try:
            contender_code = contender.wait(timeout=20)
        except subprocess.TimeoutExpired:
            contender.kill()
            raise AssertionError(
                "Contender did not acquire lock after holder termination"
            )

        print("CONTENDER EXIT CODE:", contender_code)

        assert contender_code == 0
        assert acquired.exists()

        print("LOCK RELEASED AFTER PROCESS TERMINATION: CONFIRMED")

        print("\n=== FINAL LOCK FILE ===")
        print("EXISTS:", lock_path.exists())
        print("SIZE:", lock_path.stat().st_size)

        assert lock_path.exists()
        assert lock_path.stat().st_size == 1

    finally:
        for process in (holder, contender):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=10)

print("\nNATIVE HELPER CRASH RELEASE TEST: PASSED")
