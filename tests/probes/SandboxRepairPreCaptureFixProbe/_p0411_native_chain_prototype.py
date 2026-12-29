import ctypes
import hashlib
import os
import sys
from ctypes import wintypes
from pathlib import Path

CANDIDATE = Path(sys.argv[1])
EXPECTED = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != EXPECTED:
    raise SystemExit("STOP: candidate hash mismatch")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

FILE_READ_ATTRIBUTES = 0x0080
SHARE_ALL = 0x00000001 | 0x00000002 | 0x00000004
OPEN_EXISTING = 3
OPEN_REPARSE_POINT = 0x00200000
BACKUP_SEMANTICS = 0x02000000

ATTRIBUTE_DIRECTORY = 0x00000010
ATTRIBUTE_REPARSE_POINT = 0x00000400
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("low", wintypes.DWORD),
        ("high", wintypes.DWORD),
    ]


class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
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
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.GetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(BY_HANDLE_FILE_INFORMATION),
]
kernel32.GetFileInformationByHandle.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


class ChainRejected(RuntimeError):
    pass


def prefixes(path: Path):
    path = Path(os.path.abspath(str(path)))
    parts = path.parts

    if not parts:
        raise ChainRejected("Empty path")

    current = Path(parts[0])
    result = [current]

    for part in parts[1:]:
        current = current / part
        result.append(current)

    return result


def inspect_component(component: Path, must_be_directory: bool):
    handle = kernel32.CreateFileW(
        str(component),
        FILE_READ_ATTRIBUTES,
        SHARE_ALL,
        None,
        OPEN_EXISTING,
        OPEN_REPARSE_POINT | BACKUP_SEMANTICS,
        None,
    )

    if handle == INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        raise ChainRejected(
            f"Cannot open component: {component}; "
            f"WinError={error}; {ctypes.WinError(error)}"
        )

    try:
        info = BY_HANDLE_FILE_INFORMATION()

        if not kernel32.GetFileInformationByHandle(
            handle,
            ctypes.byref(info),
        ):
            error = ctypes.get_last_error()
            raise ChainRejected(
                f"Cannot inspect component: {component}; "
                f"WinError={error}; {ctypes.WinError(error)}"
            )

        attrs = int(info.attributes)
        is_reparse = bool(attrs & ATTRIBUTE_REPARSE_POINT)
        is_directory = bool(attrs & ATTRIBUTE_DIRECTORY)

        print(
            "COMPONENT:",
            str(component),
            "| directory =", is_directory,
            "| reparse =", is_reparse,
            "| links =", int(info.links),
        )

        if is_reparse:
            raise ChainRejected(
                f"Reparse point detected: {component}"
            )

        if must_be_directory and not is_directory:
            raise ChainRejected(
                f"Intermediate component is not a directory: {component}"
            )

    finally:
        kernel32.CloseHandle(handle)


def reject_reparse_chain(path: Path):
    chain = prefixes(path)

    for index, component in enumerate(chain):
        must_be_directory = index < len(chain) - 1
        inspect_component(component, must_be_directory)

    return True


sandbox = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)

junction = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
    r"\_p048_junction_creation_probe\junction_root"
)

print("\nTEST 1: ordinary existing directory")

if not sandbox.is_dir():
    raise SystemExit(f"Missing sandbox directory: {sandbox}")

try:
    reject_reparse_chain(sandbox)
    print("RESULT: PASS — ordinary path accepted")
except Exception as exc:
    print("RESULT: FAIL —", repr(exc))
    raise

print("\nTEST 2: Junction itself")

if not junction.exists():
    raise SystemExit(
        f"Expected existing Junction not found: {junction}"
    )

try:
    reject_reparse_chain(junction)
except ChainRejected as exc:
    print("RESULT: PASS — Junction rejected")
    print("REASON:", exc)
else:
    raise SystemExit("FAIL: Junction was accepted")

print("\nTEST 3: child path through Junction")

child = junction / "nested_journals"

try:
    reject_reparse_chain(child)
except ChainRejected as exc:
    print("RESULT: PASS — parent Junction rejected")
    print("REASON:", exc)
else:
    raise SystemExit("FAIL: path through Junction was accepted")

print("\nPROTOTYPE COMPLETE")
