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
OPEN_ALWAYS = 4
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
        OPEN_ALWAYS,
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

    try:
        if os.fstat(fd).st_size == 0:
            os.write(fd, b"\0")
            os.fsync(fd)

        return fd

    except Exception:
        os.close(fd)
        raise


def worker(lock_path, moved_path, rename_blocked, acquired):
    lock_path = Path(lock_path)
    moved_path = Path(moved_path)

    print("WORKER: checking rename protection", flush=True)

    try:
        os.replace(lock_path, moved_path)
    except PermissionError as exc:
        if getattr(exc, "winerror", None) != 32:
            raise

        Path(rename_blocked).write_text(
            "blocked",
            encoding="utf-8",
        )
        print("WORKER: rename blocked by sharing mode", flush=True)
    else:
        raise AssertionError(
            "Rename unexpectedly succeeded while parent handle was open"
        )

    fd = open_lock_fd(lock_path)

    try:
        os.lseek(fd, 0, os.SEEK_SET)
        print("WORKER: waiting for byte-range lock", flush=True)

        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

        try:
            Path(acquired).write_text(
                "acquired",
                encoding="utf-8",
            )
            print("WORKER: lock acquired", flush=True)
        finally:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    finally:
        os.close(fd)

    os.replace(lock_path, moved_path)

    print("WORKER: rename succeeded after parent closed handle", flush=True)


def wait_for(path, process, timeout=15):
    path = Path(path)
    deadline = time.time() + timeout

    while not path.exists():
        if process.poll() is not None:
            raise RuntimeError(
                f"Worker exited early: {process.returncode}"
            )

        if time.time() > deadline:
            raise TimeoutError(f"Timed out waiting for {path.name}")

        time.sleep(0.05)


def main():
    module_path = Path(sys.argv[1]).resolve()
    assert module_path.is_file()

    if len(sys.argv) > 2 and sys.argv[2] == "--worker":
        worker(*sys.argv[3:])
        return

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)

        lock_path = root / ".combined.lock"
        moved_path = root / ".combined.moved"
        blocked_path = root / "rename.blocked"
        acquired_path = root / "worker.acquired"

        lock_path.write_bytes(b"\0")

        print("=== PARENT OPENS NATIVE HANDLE ===")
        parent_fd = open_lock_fd(lock_path)

        process = None
        parent_locked = False

        try:
            os.lseek(parent_fd, 0, os.SEEK_SET)
            msvcrt.locking(parent_fd, msvcrt.LK_LOCK, 1)
            parent_locked = True

            print("PARENT: LOCK ACQUIRED")

            print("\n=== START WORKER PROCESS ===")
            process = subprocess.Popen([
                sys.executable,
                str(Path(__file__).resolve()),
                str(module_path),
                "--worker",
                str(lock_path),
                str(moved_path),
                str(blocked_path),
                str(acquired_path),
            ])

            wait_for(blocked_path, process)

            print("PARENT: RENAME PROTECTION CONFIRMED")

            time.sleep(0.7)

            assert not acquired_path.exists(), (
                "Worker acquired lock while parent held it"
            )

            print("PARENT: WORKER LOCK CONTENTION CONFIRMED")

            print("\n=== RELEASE AND CLOSE PARENT HANDLE ===")

            os.lseek(parent_fd, 0, os.SEEK_SET)
            msvcrt.locking(parent_fd, msvcrt.LK_UNLCK, 1)
            parent_locked = False

            os.close(parent_fd)
            parent_fd = None

            print("PARENT: HANDLE CLOSED")

            return_code = process.wait(timeout=15)

            assert return_code == 0, (
                f"Worker failed with exit code {return_code}"
            )

            assert acquired_path.exists()
            assert moved_path.exists()
            assert not lock_path.exists()

            print("\nCOMBINED NATIVE LOCK TEST: PASSED")

        finally:
            if parent_fd is not None:
                if parent_locked:
                    try:
                        os.lseek(parent_fd, 0, os.SEEK_SET)
                        msvcrt.locking(
                            parent_fd,
                            msvcrt.LK_UNLCK,
                            1,
                        )
                    except OSError:
                        pass

                os.close(parent_fd)

            if process is not None and process.poll() is None:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
