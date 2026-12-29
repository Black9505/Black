import os
import ctypes
import tempfile
import hashlib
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


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


root = Path(__file__).resolve().parent
folder = root / "AclReplaceLockProbe"
folder.mkdir(exist_ok=True)

target = folder / "locked_target.txt"
target.write_bytes(b"ORIGINAL-LOCKED-CONTENT")

original_hash = sha256(target)
original_content = target.read_bytes()
temporary = None
handle = None

print("=== ACL COPY + LOCKED TARGET TEST ===")
print("Original SHA256:", original_hash)

try:
    fd, name = tempfile.mkstemp(
        prefix=".acl_lock_",
        suffix=".tmp",
        dir=str(folder),
    )
    temporary = Path(name)

    with os.fdopen(fd, "wb") as stream:
        stream.write(b"REPLACEMENT-CONTENT")
        stream.flush()
        os.fsync(stream.fileno())

    module.copy_owner_group_dacl(target, temporary)

    print("ACL COPY: SUCCESS")
    print("Temporary file exists:", temporary.exists())

    handle = CreateFileW(
        str(target),
        GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )

    invalid_handle = ctypes.c_void_p(-1).value

    if handle == invalid_handle:
        raise ctypes.WinError(ctypes.get_last_error())

    print("TARGET LOCK: SUCCESS (delete sharing denied)")

    replace_failed_as_expected = False

    try:
        os.replace(temporary, target)
        temporary = None
        print("UNEXPECTED: os.replace succeeded while target was locked")
    except OSError as exc:
        replace_failed_as_expected = True
        print("EXPECTED REPLACE ERROR:", repr(exc))

finally:
    if handle is not None and handle != ctypes.c_void_p(-1).value:
        CloseHandle(handle)
        handle = None

    if temporary is not None:
        temporary.unlink(missing_ok=True)

final_content = target.read_bytes()
final_hash = sha256(target)
leftovers = list(folder.glob(".acl_lock_*.tmp"))

checks = {
    "REPLACE FAILED WHILE LOCKED": replace_failed_as_expected,
    "ORIGINAL CONTENT PRESERVED": final_content == original_content,
    "ORIGINAL SHA256 PRESERVED": final_hash == original_hash,
    "TEMP FILE CLEANED": len(leftovers) == 0,
}

for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")

print("Final content:", final_content.decode("ascii"))
print("Temporary files remaining:", len(leftovers))

if not all(checks.values()):
    raise AssertionError("ACL + locked target safety test failed")

print("RESULT: PASS")
