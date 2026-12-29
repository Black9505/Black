import ctypes
import hashlib
import os
import sys
from ctypes import wintypes
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

FILE_READ_ATTRIBUTES = 0x80
SHARE_ALL = 0x1 | 0x2 | 0x4
OPEN_EXISTING = 3
OPEN_REPARSE_POINT = 0x00200000
BACKUP_SEMANTICS = 0x02000000
ATTRIBUTE_DIRECTORY = 0x10
ATTRIBUTE_REPARSE_POINT = 0x400
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]


class INFO(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("creation", FILETIME),
        ("access", FILETIME),
        ("write", FILETIME),
        ("volume", wintypes.DWORD),
        ("size_high", wintypes.DWORD),
        ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD),
        ("index_high", wintypes.DWORD),
        ("index_low", wintypes.DWORD),
    ]


kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.GetFileInformationByHandle.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(INFO)
]
kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


class Rejected(RuntimeError):
    pass


def check_existing_prefixes(path: Path):
    absolute = Path(os.path.abspath(str(path)))
    parts = absolute.parts
    current = Path(parts[0])
    missing_seen = False

    for index, part in enumerate(parts):
        if index:
            current = current / part

        must_be_directory = index < len(parts) - 1

        if missing_seen:
            continue

        handle = kernel32.CreateFileW(
            str(current),
            FILE_READ_ATTRIBUTES,
            SHARE_ALL,
            None,
            OPEN_EXISTING,
            OPEN_REPARSE_POINT | BACKUP_SEMANTICS,
            None,
        )

        if handle == INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()

            if error in (2, 3):  # ERROR_FILE_NOT_FOUND / PATH_NOT_FOUND
                missing_seen = True
                print("MISSING COMPONENT:", current)
                continue

            raise Rejected(
                f"Cannot inspect {current}: "
                f"WinError={error}; {ctypes.WinError(error)}"
            )

        try:
            info = INFO()
            if not kernel32.GetFileInformationByHandle(
                handle, ctypes.byref(info)
            ):
                error = ctypes.get_last_error()
                raise Rejected(
                    f"GetFileInformationByHandle failed: "
                    f"{current}; WinError={error}"
                )

            attrs = int(info.attributes)
            is_directory = bool(attrs & ATTRIBUTE_DIRECTORY)
            is_reparse = bool(attrs & ATTRIBUTE_REPARSE_POINT)

            print(
                "EXISTING:",
                current,
                "| directory =", is_directory,
                "| reparse =", is_reparse,
            )

            if is_reparse:
                raise Rejected(f"Reparse point: {current}")

            if must_be_directory and not is_directory:
                raise Rejected(
                    f"Intermediate component is not a directory: {current}"
                )
        finally:
            kernel32.CloseHandle(handle)

    return True


base = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

print("\nTEST 1: existing root with missing nested tail")
missing = base / "_p0411_missing_parent" / "missing_child"

if missing.exists():
    raise SystemExit("Probe path unexpectedly exists; choose a fresh path")

check_existing_prefixes(missing)
print("RESULT: PASS — missing tail accepted after checking existing ancestors")

print("\nTEST 2: ordinary file used as intermediate component")
file_path = candidate / "child"

try:
    check_existing_prefixes(file_path)
except Rejected as exc:
    print("RESULT: PASS — file component rejected")
    print("REASON:", exc)
else:
    raise SystemExit("FAIL: file used as intermediate component was accepted")

print("\nTEST 3: Junction with missing child")
junction = base / "_p048_junction_creation_probe" / "junction_root"
junction_child = junction / "_missing_child"

try:
    check_existing_prefixes(junction_child)
except Rejected as exc:
    print("RESULT: PASS — Junction rejected before missing child")
    print("REASON:", exc)
else:
    raise SystemExit("FAIL: Junction path was accepted")

print("\nMISSING COMPONENTS PROBE COMPLETE")
