import os
import ctypes
import hashlib
import tempfile
from pathlib import Path
from ctypes import wintypes
from importlib.util import spec_from_file_location, module_from_spec
import sys

V8_PATH = Path(__file__).with_name("repair_patch_acl_lazy_v10_experimental.py")
V8_SPEC = spec_from_file_location("repair_patch_v8_adapter", V8_PATH)
V8_MODULE = module_from_spec(V8_SPEC)
sys.modules[V8_SPEC.name] = V8_MODULE
V8_SPEC.loader.exec_module(V8_MODULE)

class V8Adapter:
    copy_owner_group_dacl = staticmethod(V8_MODULE.copy_owner_group_dacl)

module = V8Adapter()

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_READ = 0x80000000
FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80

CreateFileW = kernel32.CreateFileW
CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    wintypes.HANDLE,
]
CreateFileW.restype = wintypes.HANDLE

CloseHandle = kernel32.CloseHandle
CloseHandle.argtypes = [wintypes.HANDLE]
CloseHandle.restype = wintypes.BOOL

INVALID_HANDLE = ctypes.c_void_p(-1).value


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_with_acl(target, content):
    fd, name = tempfile.mkstemp(
        prefix=".rollback_probe_",
        suffix=".tmp",
        dir=str(target.parent),
    )
    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())

        module.copy_owner_group_dacl(target, temporary)
        identity = os.stat(temporary)
        identity = (identity.st_dev, identity.st_ino)

        os.replace(temporary, target)
        temporary = None

        return identity

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


root = Path(__file__).resolve().parent
folder = root / "MultiFileAclRollbackProbe"
folder.mkdir(exist_ok=True)

first = folder / "first.txt"
second = folder / "second.txt"

first_original = b"FIRST-ORIGINAL"
second_original = b"SECOND-ORIGINAL"

first.write_bytes(first_original)
second.write_bytes(second_original)

first_hash = digest(first)
second_hash = digest(second)

print("=== MULTI-FILE ACL ROLLBACK TEST ===")
print("First original SHA256:", first_hash)
print("Second original SHA256:", second_hash)

first_replaced = False
lock_handle = None
replace_error = None

try:
    replace_with_acl(first, b"FIRST-REPLACEMENT")
    first_replaced = True
    print("FIRST REPLACEMENT: SUCCESS")

    lock_handle = CreateFileW(
        str(second),
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    if lock_handle == INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())

    print("SECOND TARGET LOCK: SUCCESS")

    try:
        replace_with_acl(second, b"SECOND-REPLACEMENT")
        print("UNEXPECTED: SECOND REPLACEMENT SUCCEEDED")
    except OSError as exc:
        replace_error = exc
        print("EXPECTED SECOND REPLACEMENT ERROR:", repr(exc))

finally:
    if lock_handle is not None and lock_handle != INVALID_HANDLE:
        CloseHandle(lock_handle)
        lock_handle = None

if first_replaced and replace_error is not None:
    replace_with_acl(first, first_original)
    print("ROLLBACK FIRST FILE: SUCCESS")

checks = {
    "FIRST ORIGINAL RESTORED": first.read_bytes() == first_original,
    "SECOND ORIGINAL PRESERVED": second.read_bytes() == second_original,
    "FIRST ORIGINAL HASH RESTORED": digest(first) == first_hash,
    "SECOND ORIGINAL HASH PRESERVED": digest(second) == second_hash,
    "NO TEMP FILES LEFT": not list(folder.glob(".rollback_probe_*.tmp")),
}

for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")

print("First final content:", first.read_bytes().decode("ascii"))
print("Second final content:", second.read_bytes().decode("ascii"))

if not all(checks.values()):
    raise AssertionError("Multi-file rollback test failed")

print("RESULT: PASS")
