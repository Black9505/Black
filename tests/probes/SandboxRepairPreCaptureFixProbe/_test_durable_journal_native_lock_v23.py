import ctypes
import msvcrt
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
SHARE_READ_WRITE = 0x01 | 0x02
OPEN_EXISTING = 3
OPEN_REPARSE = 0x00200000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def open_lock_fd(path):
    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | GENERIC_WRITE,
        SHARE_READ_WRITE,
        None,
        OPEN_EXISTING,
        OPEN_REPARSE,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        fd = msvcrt.open_osfhandle(
            int(handle),
            os.O_RDWR | os.O_BINARY,
        )
    except Exception:
        kernel32.CloseHandle(handle)
        raise

    return fd


def worker(lock_path, attempt_path, acquired_path):
    fd = open_lock_fd(Path(lock_path))

    try:
        os.lseek(fd, 0, os.SEEK_SET)
        Path(attempt_path).write_text("attempting", encoding="utf-8")

        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

        try:
            Path(acquired_path).write_text("acquired", encoding="utf-8")
            time.sleep(0.3)
        finally:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    finally:
        os.close(fd)


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    if len(sys.argv) > 2 and sys.argv[2] == "--worker":
        worker(
            sys.argv[3],
            sys.argv[4],
            sys.argv[5],
        )
        return

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        lock_path = root / ".native.lock"
        attempt_path = root / "worker.attempt"
        acquired_path = root / "worker.acquired"

        lock_path.write_bytes(b"\0")

        print("=== PARENT OPENS NATIVE LOCK HANDLE ===")
        parent_fd = open_lock_fd(lock_path)

        process = None

        try:
            os.lseek(parent_fd, 0, os.SEEK_SET)
            msvcrt.locking(parent_fd, msvcrt.LK_LOCK, 1)
            print("PARENT LOCK: ACQUIRED")

            print("\n=== START SECOND PROCESS ===")
            process = subprocess.Popen([
                sys.executable,
                str(Path(__file__).resolve()),
                str(module_path),
                "--worker",
                str(lock_path),
                str(attempt_path),
                str(acquired_path),
            ])

            deadline = time.time() + 10

            while not attempt_path.exists():
                if process.poll() is not None:
                    raise RuntimeError(
                        f"Worker exited early: {process.returncode}"
                    )
                if time.time() > deadline:
                    raise TimeoutError("Worker did not start")
                time.sleep(0.05)

            print("WORKER: ATTEMPTING LOCK")

            time.sleep(0.7)

            assert not acquired_path.exists(), (
                "Worker acquired lock while parent still held it"
            )

            print("WORKER BLOCKED: CONFIRMED")

            print("\n=== PARENT RELEASES LOCK ===")
            os.lseek(parent_fd, 0, os.SEEK_SET)
            msvcrt.locking(parent_fd, msvcrt.LK_UNLCK, 1)
            print("PARENT LOCK: RELEASED")

            return_code = process.wait(timeout=15)
            assert return_code == 0, (
                f"Worker failed with exit code {return_code}"
            )

            assert acquired_path.exists(), (
                "Worker did not acquire lock after parent release"
            )

            print("WORKER LOCK: ACQUIRED AFTER RELEASE")
            print("\nNATIVE HANDLE + MSVCRT LOCK TEST: PASSED")

        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()

            os.close(parent_fd)


if __name__ == "__main__":
    main()
