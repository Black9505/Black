import ctypes
import hashlib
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
ERROR_SHARING_VIOLATION = 32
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

def win_error(label):
    code = ctypes.get_last_error()
    return OSError(code, f"{label}; WinError={code}")

def check(ok, label):
    if not ok:
        raise win_error(label)

def create_file(path, access, share, disposition):
    ctypes.set_last_error(0)
    handle = kernel32.CreateFileW(
        str(path),
        access,
        share,
        None,
        disposition,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        return None, ctypes.get_last_error()
    return handle, 0

def get_identity(handle):
    info = BY_HANDLE_FILE_INFORMATION()
    check(
        kernel32.GetFileInformationByHandle(
            handle,
            ctypes.byref(info),
        ),
        "GetFileInformationByHandle",
    )
    return (
        info.dwVolumeSerialNumber,
        info.nFileIndexHigh,
        info.nFileIndexLow,
    )

def read_handle(handle, size):
    new_position = ctypes.c_longlong()
    check(
        kernel32.SetFilePointerEx(
            handle,
            0,
            ctypes.byref(new_position),
            FILE_BEGIN,
        ),
        "SetFilePointerEx",
    )

    buffer = ctypes.create_string_buffer(size)
    read_count = wintypes.DWORD()

    check(
        kernel32.ReadFile(
            handle,
            buffer,
            size,
            ctypes.byref(read_count),
            None,
        ),
        "ReadFile",
    )

    return buffer.raw[:read_count.value]

def attempt(label, operation):
    try:
        operation()
    except OSError as exc:
        code = getattr(exc, "winerror", None)
        if code is None:
            code = getattr(exc, "errno", None)

        print(f"{label}: BLOCKED; error={code}; {exc}")
        return code

    raise AssertionError(f"{label}: UNEXPECTEDLY SUCCEEDED")

def main():
    payload = b"V16 HANDLE OWNED FILE CONTENT"
    replacement_data = b"EXTERNAL REPLACEMENT CONTENT"

    with tempfile.TemporaryDirectory(prefix="black_v16_handle_") as temp:
        root = Path(temp)
        target = root / "owned.bin"
        replacement = root / "replacement.bin"

        replacement.write_bytes(replacement_data)

        handle, error = create_file(
            target,
            GENERIC_READ | GENERIC_WRITE | DELETE,
            0,
            CREATE_NEW,
        )

        if handle is None:
            raise OSError(error, "CreateFileW CREATE_NEW failed")

        print("CREATE_NEW: PASS")
        print("SHARE MODE: 0")
        print("HANDLE IDENTITY:", get_identity(handle))

        try:
            buffer = ctypes.create_string_buffer(payload)
            written = wintypes.DWORD()

            check(
                kernel32.WriteFile(
                    handle,
                    buffer,
                    len(payload),
                    ctypes.byref(written),
                    None,
                ),
                "WriteFile",
            )

            if written.value != len(payload):
                raise AssertionError("Short write")

            check(
                kernel32.FlushFileBuffers(handle),
                "FlushFileBuffers",
            )

            original_identity = get_identity(handle)
            print("WRITE THROUGH OWN HANDLE: PASS")

            # Attempt 1: another ordinary Python file handle writes in place.
            def external_write():
                with target.open("r+b") as stream:
                    stream.write(b"ATTACK")

            write_error = attempt("EXTERNAL IN-PLACE WRITE", external_write)
            if write_error not in (13, ERROR_SHARING_VIOLATION):
                raise AssertionError(
                    f"Expected sharing violation 32, got {write_error}"
                )

            # Attempt 2: another process requests DELETE access.
            competitor, competitor_error = create_file(
                target,
                DELETE,
                0x00000001 | 0x00000002 | 0x00000004,
                3,
            )

            if competitor is not None:
                kernel32.CloseHandle(competitor)
                raise AssertionError("External DELETE handle unexpectedly opened")

            print(
                "EXTERNAL DELETE HANDLE: BLOCKED; "
                f"error={competitor_error}"
            )

            if competitor_error != ERROR_SHARING_VIOLATION:
                raise AssertionError(
                    f"Expected sharing violation 32, got {competitor_error}"
                )

            # Attempt 3: pathname deletion.
            unlink_error = attempt(
                "PATH UNLINK",
                lambda: target.unlink(),
            )
            if unlink_error not in (13, ERROR_SHARING_VIOLATION):
                raise AssertionError(
                    f"Expected sharing violation 32, got {unlink_error}"
                )

            # Attempt 4: replace the target path with another file.
            replace_error = attempt(
                "PATH REPLACE",
                lambda: os.replace(replacement, target),
            )
            if replace_error not in (5, 13, ERROR_SHARING_VIOLATION):
                raise AssertionError(
                    f"Expected sharing violation 32, got {replace_error}"
                )

            # The original handle must still reference the same unchanged object.
            actual_data = read_handle(handle, len(payload))
            current_identity = get_identity(handle)

            if actual_data != payload:
                raise AssertionError(
                    f"Handle content changed: {actual_data!r}"
                )

            if current_identity != original_identity:
                raise AssertionError("Handle identity changed")

            if not target.exists():
                raise AssertionError("Target path unexpectedly disappeared")

            print("OWN HANDLE CONTENT AFTER ATTACKS: PASS")
            print("HANDLE IDENTITY AFTER ATTACKS: PASS")
            print(
                "CONTENT SHA256:",
                hashlib.sha256(actual_data).hexdigest(),
            )

            # Delete the exact object referenced by the held handle.
            disposition = FILE_DISPOSITION_INFO()
            disposition.DeleteFile = True

            check(
                kernel32.SetFileInformationByHandle(
                    handle,
                    FILE_DISPOSITION_INFO_CLASS,
                    ctypes.byref(disposition),
                    ctypes.sizeof(disposition),
                ),
                "SetFileInformationByHandle(FileDispositionInfo)",
            )

            print("HANDLE-BASED DELETE MARK: PASS")

        finally:
            kernel32.CloseHandle(handle)

        if target.exists():
            raise AssertionError(
                "Target still exists after closing delete-marked handle"
            )

        print("TARGET ABSENT AFTER HANDLE CLOSE: PASS")
        print("REPLACEMENT SOURCE PRESERVED:", replacement.exists())
        print("WINDOWS HANDLE PROBE: PASS")

if __name__ == "__main__":
    main()
