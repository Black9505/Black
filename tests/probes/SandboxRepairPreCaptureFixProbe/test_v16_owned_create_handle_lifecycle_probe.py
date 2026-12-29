import ctypes
import os
import tempfile
from ctypes import wintypes
from pathlib import Path


if os.name != "nt":
    raise RuntimeError("This probe requires Windows")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
DELETE = 0x00010000

CREATE_NEW = 1
FILE_ATTRIBUTE_NORMAL = 0x00000080
FILE_BEGIN = 0
FILE_DISPOSITION_INFO_CLASS = 4

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", wintypes.DWORD),
        ("ftCreationTime", FILETIME),
        ("ftLastAccessTime", FILETIME),
        ("ftLastWriteTime", FILETIME),
        ("dwVolumeSerialNumber", wintypes.DWORD),
        ("nFileSizeHigh", wintypes.DWORD),
        ("nFileSizeLow", wintypes.DWORD),
        ("nNumberOfLinks", wintypes.DWORD),
        ("nFileIndexHigh", wintypes.DWORD),
        ("nFileIndexLow", wintypes.DWORD),
    ]


class FILE_DISPOSITION_INFO(ctypes.Structure):
    _fields_ = [("DeleteFile", wintypes.BOOL)]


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

kernel32.WriteFile.argtypes = [
    wintypes.HANDLE,
    wintypes.LPCVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID,
]
kernel32.WriteFile.restype = wintypes.BOOL

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID,
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
kernel32.FlushFileBuffers.restype = wintypes.BOOL

kernel32.SetFilePointerEx.argtypes = [
    wintypes.HANDLE,
    ctypes.c_longlong,
    ctypes.POINTER(ctypes.c_longlong),
    wintypes.DWORD,
]
kernel32.SetFilePointerEx.restype = wintypes.BOOL

kernel32.GetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
]
kernel32.GetFileInformationByHandle.restype = wintypes.BOOL

kernel32.SetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.DWORD,
]
kernel32.SetFileInformationByHandle.restype = wintypes.BOOL


def win_check(ok, label):
    if not ok:
        code = ctypes.get_last_error()
        raise OSError(code, f"{label}; WinError={code}")


class OwnedCreateHandle:
    """
    Experimental owner for one CREATE_NEW file handle.

    The handle is intentionally opened with share mode zero.
    Closing without mark_delete preserves the file.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.handle = None
        self.delete_marked = False

        ctypes.set_last_error(0)
        handle = kernel32.CreateFileW(
            str(self.path),
            GENERIC_READ | GENERIC_WRITE | DELETE,
            0,
            None,
            CREATE_NEW,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )

        if handle is None or handle == INVALID_HANDLE_VALUE:
            code = ctypes.get_last_error()
            raise OSError(code, f"CreateFileW CREATE_NEW failed: {self.path}")

        self.handle = handle

    def _require_open(self):
        if self.handle is None:
            raise RuntimeError("Handle is already closed")

    def identity(self):
        self._require_open()

        info = BY_HANDLE_FILE_INFORMATION()
        win_check(
            kernel32.GetFileInformationByHandle(
                self.handle,
                ctypes.byref(info),
            ),
            "GetFileInformationByHandle",
        )

        return (
            int(info.dwVolumeSerialNumber),
            int(info.nFileIndexHigh),
            int(info.nFileIndexLow),
        )

    def write_all(self, data):
        self._require_open()

        view = memoryview(data)
        offset = 0

        while offset < len(view):
            chunk = bytes(view[offset:offset + 65536])
            buffer = ctypes.create_string_buffer(chunk)
            written = wintypes.DWORD()

            win_check(
                kernel32.WriteFile(
                    self.handle,
                    buffer,
                    len(chunk),
                    ctypes.byref(written),
                    None,
                ),
                "WriteFile",
            )

            if written.value <= 0 or written.value > len(chunk):
                raise OSError("Invalid or zero-length WriteFile result")

            offset += written.value

    def flush(self):
        self._require_open()
        win_check(
            kernel32.FlushFileBuffers(self.handle),
            "FlushFileBuffers",
        )

    def read_all(self):
        self._require_open()

        info = BY_HANDLE_FILE_INFORMATION()
        win_check(
            kernel32.GetFileInformationByHandle(
                self.handle,
                ctypes.byref(info),
            ),
            "GetFileInformationByHandle",
        )

        size = (
            (int(info.nFileSizeHigh) << 32)
            | int(info.nFileSizeLow)
        )

        new_position = ctypes.c_longlong()
        win_check(
            kernel32.SetFilePointerEx(
                self.handle,
                0,
                ctypes.byref(new_position),
                FILE_BEGIN,
            ),
            "SetFilePointerEx",
        )

        result = bytearray()

        while len(result) < size:
            amount = min(65536, size - len(result))
            buffer = ctypes.create_string_buffer(amount)
            count = wintypes.DWORD()

            win_check(
                kernel32.ReadFile(
                    self.handle,
                    buffer,
                    amount,
                    ctypes.byref(count),
                    None,
                ),
                "ReadFile",
            )

            if count.value == 0:
                raise OSError("Unexpected EOF while reading owned handle")

            result.extend(buffer.raw[:count.value])

        return bytes(result)

    def mark_delete(self):
        self._require_open()

        disposition = FILE_DISPOSITION_INFO()
        disposition.DeleteFile = True

        win_check(
            kernel32.SetFileInformationByHandle(
                self.handle,
                FILE_DISPOSITION_INFO_CLASS,
                ctypes.byref(disposition),
                ctypes.sizeof(disposition),
            ),
            "SetFileInformationByHandle(FileDispositionInfo)",
        )

        self.delete_marked = True

    def close(self):
        if self.handle is None:
            return

        handle = self.handle
        self.handle = None

        win_check(
            kernel32.CloseHandle(handle),
            "CloseHandle",
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def test_successful_create_and_close(root):
    target = root / "success.txt"
    payload = b"SUCCESSFUL OWNED FILE"

    with OwnedCreateHandle(target) as owner:
        identity_before = owner.identity()
        owner.write_all(payload)
        owner.flush()

        require(owner.read_all() == payload, "Handle readback mismatch")
        require(owner.identity() == identity_before, "Identity changed")

    require(target.is_file(), "Successful file disappeared after close")
    require(target.read_bytes() == payload, "Successful file content mismatch")

    print("TEST 1: PASS - successful create, verify and close")
    print("  Identity:", identity_before)


def test_partial_write_survives_exception(root):
    target = root / "partial.txt"
    partial = b"PARTIAL DATA MUST SURVIVE"

    try:
        with OwnedCreateHandle(target) as owner:
            owner.write_all(partial)
            owner.flush()
            raise RuntimeError("INJECTED WRITE INTERRUPTION")
    except RuntimeError as exc:
        require(
            str(exc) == "INJECTED WRITE INTERRUPTION",
            "Unexpected exception",
        )
    else:
        raise AssertionError("Injected interruption was not raised")

    require(target.is_file(), "Partial file was unexpectedly deleted")
    require(
        target.read_bytes() == partial,
        "Partial content was not preserved",
    )

    print("TEST 2: PASS - partial file preserved after exception")


def test_handle_based_rollback(root):
    target = root / "rollback.txt"
    payload = b"OWNED FILE TO ROLLBACK"

    owner = OwnedCreateHandle(target)
    try:
        identity_before = owner.identity()
        owner.write_all(payload)
        owner.flush()

        require(owner.read_all() == payload, "Pre-rollback data mismatch")
        require(owner.identity() == identity_before, "Pre-rollback identity mismatch")

        owner.mark_delete()
        require(owner.delete_marked, "Delete state was not recorded")
    finally:
        owner.close()

    require(not target.exists(), "Handle-marked file still exists")

    print("TEST 3: PASS - exact owned file removed through held handle")


def test_external_attacks_blocked_before_handle_rollback(root):
    target = root / "protected.txt"
    replacement = root / "replacement.tmp"

    payload = b"ORIGINAL OWNED CONTENT"
    external = b"EXTERNAL CONTENT MUST NOT REPLACE ORIGINAL"

    replacement.write_bytes(external)
    owner = OwnedCreateHandle(target)

    try:
        owner.write_all(payload)
        owner.flush()
        original_identity = owner.identity()

        operations = [
            (
                "external in-place write",
                lambda: target.open("r+b").close(),
            ),
            (
                "pathname unlink",
                lambda: target.unlink(),
            ),
            (
                "pathname replace",
                lambda: os.replace(replacement, target),
            ),
        ]

        for label, operation in operations:
            try:
                operation()
            except OSError as exc:
                print(
                    f"  {label}: BLOCKED "
                    f"(errno={getattr(exc, 'errno', None)}, "
                    f"winerror={getattr(exc, 'winerror', None)})"
                )
            else:
                raise AssertionError(f"{label} unexpectedly succeeded")

        require(
            owner.read_all() == payload,
            "Owned handle content changed after external attempts",
        )
        require(
            owner.identity() == original_identity,
            "Owned handle identity changed after external attempts",
        )
        require(target.is_file(), "Target path disappeared unexpectedly")
        require(replacement.is_file(), "Replacement source was consumed")

        owner.mark_delete()
    finally:
        owner.close()

    require(not target.exists(), "Owned target survived handle rollback")
    require(replacement.is_file(), "Replacement source was deleted")

    print("TEST 4: PASS - external attacks blocked; handle rollback succeeded")


def main():
    if os.name != "nt":
        raise RuntimeError("Windows-only probe")

    with tempfile.TemporaryDirectory(prefix="black_v16_owned_lifecycle_") as temp:
        root = Path(temp)

        tests = [
            test_successful_create_and_close,
            test_partial_write_survives_exception,
            test_handle_based_rollback,
            test_external_attacks_blocked_before_handle_rollback,
        ]

        failures = []

        for test in tests:
            try:
                test(root)
            except BaseException as exc:
                failures.append((test.__name__, exc))
                print("FAIL:", test.__name__, repr(exc))

        print()
        print("========== V16 HANDLE LIFECYCLE SUMMARY ==========")
        print("Passed:", len(tests) - len(failures))
        print("Failed:", len(failures))

        if failures:
            for name, exc in failures:
                print("FAILURE DETAIL:", name, repr(exc))
            raise SystemExit(1)

        print("ALL 4 HANDLE LIFECYCLE TESTS PASSED")


if __name__ == "__main__":
    main()