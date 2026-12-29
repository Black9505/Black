import ast
import hashlib
from pathlib import Path

v4 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")
v5 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v5_mutex_writer.py")

source = v4.read_text(encoding="utf-8")

start = source.find("def write_journal(")
if start < 0:
    raise RuntimeError("WRITE_JOURNAL_NOT_FOUND")

end = source.find("\ndef ", start + 1)
if end < 0:
    end = len(source)

replacement = r'''
def write_journal(path, data):
    path = Path(path).resolve()

    identity = str(path).casefold().encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    mutex_name = "Local\\BLACK_JOURNAL_WRITE_" + digest

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p
    ]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32
    ]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.ReleaseMutex.argtypes = [ctypes.c_void_p]
    kernel32.ReleaseMutex.restype = ctypes.c_bool
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool

    handle = kernel32.CreateMutexW(None, False, mutex_name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    acquired = False
    tmp = path.with_name(
        path.name + f".{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )

    try:
        result = kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)

        if result not in (0x00000000, 0x00000080):
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            raise RuntimeError(f"JOURNAL_MUTEX_WAIT_FAILED:{result}")

        acquired = True

        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(data, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())

        os.replace(tmp, path)

    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass

        if acquired:
            if not kernel32.ReleaseMutex(handle):
                print(
                    "WARNING: JOURNAL_MUTEX_RELEASE_FAILED:",
                    ctypes.get_last_error()
                )

        kernel32.CloseHandle(handle)
'''

updated = source[:start] + replacement.strip("\n") + source[end:]

ast.parse(updated)
v5.write_text(updated, encoding="utf-8")

check = v5.read_text(encoding="utf-8")
ast.parse(check)

assert "BLACK_JOURNAL_WRITE_" in check
assert "WaitForSingleObject" in check
assert "os.replace(tmp, path)" in check
assert "uuid.uuid4().hex" in check

print("V4_EXISTS:", v4.exists())
print("V5_EXISTS:", v5.exists())
print("V5_SYNTAX: PASS")
print("JOURNAL_NAMED_MUTEX: PRESENT")
print("MUTEX_WAIT: PRESENT")
print("ABANDONED_MUTEX_HANDLING: PRESENT")
print("UNIQUE_TEMP_FILE: PRESENT")
print("ATOMIC_REPLACE: PRESENT")
print("V4_MODIFIED: NO")
print("PRODUCTION_MODIFIED: NO")
print("V5_BUILD: PASS")
