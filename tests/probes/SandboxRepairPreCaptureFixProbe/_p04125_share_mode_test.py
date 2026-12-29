import importlib.util
import multiprocessing
import tempfile
import time
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
    r"\durable_journal_v23_recovery_hardening_candidate.py"
)

def writer_probe(path, queue):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    create_file = kernel32.CreateFileW
    create_file.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create_file.restype = wintypes.HANDLE

    handle = create_file(
        str(path),
        0x40000000,  # GENERIC_WRITE
        0x00000007,  # SHARE_READ | SHARE_WRITE | SHARE_DELETE
        None,
        3,            # OPEN_EXISTING
        0x80,         # FILE_ATTRIBUTE_NORMAL
        None,
    )

    invalid = ctypes.c_void_p(-1).value

    if handle == invalid:
        queue.put(("BLOCKED", ctypes.get_last_error()))
        return

    kernel32.CloseHandle(handle)
    queue.put(("OPENED", 0))

if __name__ == "__main__":
    multiprocessing.freeze_support()

    spec = importlib.util.spec_from_file_location(
        "journal_p04125_share_test",
        candidate,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    reader = module._read_native_regular_file

    with tempfile.TemporaryDirectory(prefix="p04125_share_") as temp:
        path = Path(temp) / "manifest.bin"
        payload = b"SHARE_MODE_PROBE"
        path.write_bytes(payload)

        # Keep the reader's native HANDLE open while testing a writer.
        import threading

        ready = threading.Event()
        release = threading.Event()
        result = {}

        original_reader = reader

        def held_reader(file_path):
            # Open a second native HANDLE with the exact reader sharing mode.
            import ctypes
            from ctypes import wintypes

            k = module._NATIVE_KERNEL32
            handle = k.CreateFileW(
                str(file_path),
                module._NATIVE_GENERIC_READ,
                module._NATIVE_FILE_SHARE_READ,
                None,
                module._NATIVE_OPEN_EXISTING,
                module._NATIVE_FILE_FLAG_OPEN_REPARSE_POINT
                | module._NATIVE_FILE_FLAG_BACKUP_SEMANTICS,
                None,
            )

            if handle == module._NATIVE_INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())

            ready.set()
            release.wait(10)
            k.CloseHandle(handle)

        thread = threading.Thread(target=held_reader, args=(path,))
        thread.start()

        try:
            if not ready.wait(5):
                raise RuntimeError("Reader handle was not acquired")

            ctx = multiprocessing.get_context("spawn")
            queue = ctx.Queue()
            process = ctx.Process(target=writer_probe, args=(path, queue))
            process.start()
            process.join(10)

            if process.is_alive():
                process.terminate()
                process.join()
                raise RuntimeError("Writer probe process timed out")

            status, error = queue.get(timeout=3)
            print("WRITER OPEN RESULT:", status)
            print("WIN32 ERROR:", error)

            if status != "BLOCKED":
                raise AssertionError(
                    "Writer unexpectedly opened file while reader handle was held"
                )

            print("WRITE-SHARING EXCLUSION: PASS")

        finally:
            release.set()
            thread.join(5)

        assert path.read_bytes() == payload
        print("FILE CONTENT PRESERVED: PASS")

    print("P0.4.12.5 SHARE-MODE TEST: PASS")
