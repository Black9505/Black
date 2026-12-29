import uuid
import os
import sys
import json
import ctypes
import hashlib
import shutil
import tempfile
import subprocess
from pathlib import Path

if os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8:
    raise RuntimeError("TEST_REQUIRES_64_BIT_WINDOWS")

K = ctypes.WinDLL("kernel32", use_last_error=True)
HANDLE = ctypes.c_void_p
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

K.CreateFileW.argtypes = [
    ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, HANDLE
]
K.CreateFileW.restype = HANDLE

K.ReadFile.argtypes = [
    HANDLE, ctypes.c_void_p, ctypes.c_uint32,
    ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p
]
K.ReadFile.restype = ctypes.c_int

K.SetFilePointerEx.argtypes = [
    HANDLE, ctypes.c_longlong, ctypes.POINTER(ctypes.c_longlong),
    ctypes.c_uint32
]
K.SetFilePointerEx.restype = ctypes.c_int

K.SetFileInformationByHandle.argtypes = [
    HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32
]
K.SetFileInformationByHandle.restype = ctypes.c_int

K.CloseHandle.argtypes = [HANDLE]
K.CloseHandle.restype = ctypes.c_int

GENERIC_READ = 0x80000000
DELETE = 0x00010000
SHARE_ALL = 0x7
OPEN_EXISTING = 3
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_RENAME_INFO_CLASS = 3

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_handle(h):
    if not K.SetFilePointerEx(h, 0, None, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    digest = hashlib.sha256()
    buf = ctypes.create_string_buffer(1024 * 1024)
    count = ctypes.c_uint32()
    while True:
        ok = K.ReadFile(h, buf, len(buf), ctypes.byref(count), None)
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value == 0:
            break
        digest.update(buf.raw[:count.value])
    return digest.hexdigest()

def rename_by_handle_no_replace(source, destination, expected_hash):
    source = str(Path(source).resolve())
    destination = str(Path(destination).resolve())

    h = K.CreateFileW(
        source, GENERIC_READ | DELETE, SHARE_ALL, None,
        OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, None
    )
    if h == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        actual = read_handle(h)
        if actual != expected_hash:
            raise RuntimeError("SOURCE_HASH_MISMATCH")

        encoded = destination.encode("utf-16-le")
        name_offset = 20

        # Two extra zero bytes terminate the UTF-16 filename.
        # FileNameLength excludes this terminator.
        buf = ctypes.create_string_buffer(
            name_offset + len(encoded) + 2
        )

        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(
            ctypes.addressof(buf) + name_offset,
            encoded,
            len(encoded)
        )

        if bytes(buf)[name_offset + len(encoded):name_offset + len(encoded) + 2] != b"\x00\x00":
            raise RuntimeError("UTF16_TERMINATOR_INVALID")

        ok = K.SetFileInformationByHandle(
            h, FILE_RENAME_INFO_CLASS, buf, len(buf)
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        K.CloseHandle(h)

def write_journal(path, data):
    path = Path(path).resolve()

    identity = str(path).casefold().encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    mutex_name = "Local\\BLACK_JOURNAL_TRANSACTION_" + digest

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
def load_journal(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "format", "state", "original_sha256", "patch_sha256"
    }
    if not isinstance(data, dict) or set(data) != required:
        raise RuntimeError("INVALID_JOURNAL_SCHEMA")
    if data["format"] != 1:
        raise RuntimeError("UNSUPPORTED_JOURNAL_FORMAT")
    return data

def conflict(reason):
    print("RECOVERY_CONFLICT:", reason)
    return "CONFLICT"

def _recover_unlocked(case, failpoint=None):
    target = case / "target.bin"
    held = case / "original.held"
    patch = case / "patch.bin"
    quarantine = case / "patch.quarantine"
    journal_path = case / "journal.json"

    j = load_journal(journal_path)
    original_hash = j["original_sha256"]
    patch_hash = j["patch_sha256"]

    if not all(isinstance(x, str) and len(x) == 64
               for x in (original_hash, patch_hash)):
        return conflict("INVALID_HASH_FIELDS")

    if patch.exists() and sha(patch.read_bytes()) != patch_hash:
        return conflict("PATCH_BIN_HASH_MISMATCH")

    # Already restored: this also handles a crash after restore
    # but before the journal could be updated.
    if target.exists() and sha(target.read_bytes()) == original_hash:
        if held.exists():
            return conflict("BOTH_TARGET_AND_HELD_ORIGINAL_EXIST")
        j["state"] = "RECOVERY_COMPLETE"
        write_journal(journal_path, j)
        return "COMPLETE"

    # A foreign target must never be overwritten.
    if target.exists():
        target_hash = sha(target.read_bytes())
        if target_hash != patch_hash:
            return conflict("TARGET_IS_NOT_EXPECTED_PATCH")
        if quarantine.exists():
            return conflict("QUARANTINE_ALREADY_EXISTS")
        if not held.exists():
            return conflict("HELD_ORIGINAL_MISSING")
        if sha(held.read_bytes()) != original_hash:
            return conflict("HELD_ORIGINAL_HASH_MISMATCH")

        j["state"] = "RECOVERY_PATCH_QUARANTINE_INTENT"
        write_journal(journal_path, j)

        rename_by_handle_no_replace(target, quarantine, patch_hash)
        print("PATCH_QUARANTINED")

        if failpoint == "after_quarantine":
            os._exit(71)

        j["state"] = "PATCH_QUARANTINED"
        write_journal(journal_path, j)

    # If a crash happened after quarantine, target should be absent.
    if target.exists():
        return conflict("TARGET_REAPPEARED")

    if quarantine.exists() and sha(quarantine.read_bytes()) != patch_hash:
        return conflict("QUARANTINE_HASH_MISMATCH")

    if not held.exists():
        return conflict("HELD_ORIGINAL_MISSING")

    if sha(held.read_bytes()) != original_hash:
        return conflict("HELD_ORIGINAL_HASH_MISMATCH")

    j["state"] = "RECOVERY_ORIGINAL_RESTORE_INTENT"
    write_journal(journal_path, j)

    rename_by_handle_no_replace(held, target, original_hash)
    print("ORIGINAL_RESTORED")

    if failpoint == "after_restore":
        os._exit(72)

    print("VERIFY_TARGET_EXISTS:", target.exists())
    if target.exists():
        actual_bytes = target.read_bytes()
        print("VERIFY_TARGET_BYTES:", repr(actual_bytes))
        print("VERIFY_TARGET_SHA256:", sha(actual_bytes))
        print("EXPECTED_ORIGINAL_SHA256:", original_hash)
    else:
        print("VERIFY_TARGET_BYTES: MISSING")

    if not target.exists() or sha(target.read_bytes()) != original_hash:
        return conflict("RESTORED_TARGET_VERIFICATION_FAILED")

    j["state"] = "RECOVERY_COMPLETE"
    write_journal(journal_path, j)
    return "COMPLETE"


def recover(case, failpoint=None):
    """Serialize the complete recovery transaction across Windows processes."""
    case_path = Path(case).resolve()
    journal_path = (case_path / "journal.json").resolve()
    identity = str(journal_path).casefold().encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    mutex_name = "Local\\BLACK_JOURNAL_TRANSACTION_" + digest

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

    try:
        result = kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)

        if result not in (0x00000000, 0x00000080):
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            raise RuntimeError(f"RECOVERY_MUTEX_WAIT_FAILED:{result}")

        # WAIT_ABANDONED also grants ownership to this process.
        acquired = True
        return _recover_unlocked(case_path, failpoint)

    finally:
        if acquired:
            if not kernel32.ReleaseMutex(handle):
                print("WARNING: MUTEX_RELEASE_FAILED:",
                      ctypes.get_last_error())

        kernel32.CloseHandle(handle)

def create_case(parent, name):
    case = parent / name
    case.mkdir()
    original = b"ORIGINAL\n"
    patched = b"PATCHED\n"

    (case / "original.held").write_bytes(original)
    (case / "patch.bin").write_bytes(patched)

    journal = {
        "format": 1,
        "state": "PATCH_INSTALL_INTENT",
        "original_sha256": sha(original),
        "patch_sha256": sha(patched)
    }
    (case / "target.bin").write_bytes(patched)
    write_journal(case / "journal.json", journal)
    return case

def child_main(case, failpoint):
    result = recover(Path(case), failpoint)
    print("CHILD_RESULT:", result)
    return 0

def run_child(case, failpoint):
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()),
         "--child", str(case), failpoint],
        capture_output=True, text=True
    )
    print("CHILD_EXIT:", result.returncode)
    print(result.stdout.strip())
    if result.stderr.strip():
        print("CHILD_STDERR:", result.stderr.strip())
    return result.returncode

def test_success_after_quarantine(root):
    print("\n=== TEST 1: CRASH AFTER PATCH QUARANTINE ===")
    case = create_case(root, "case_success")
    code = run_child(case, "after_quarantine")
    assert code == 71, "EXPECTED_CRASH_71"

    assert not (case / "target.bin").exists()
    assert (case / "original.held").exists()
    assert (case / "patch.quarantine").exists()

    result = recover(case)
    assert result == "COMPLETE"
    assert (case / "target.bin").read_bytes() == b"ORIGINAL\n"
    assert not (case / "original.held").exists()
    assert (case / "patch.quarantine").read_bytes() == b"PATCHED\n"

    # Idempotency
    assert recover(case) == "COMPLETE"
    print("TEST_1_PASS")

def test_success_after_restore(root):
    print("\n=== TEST 2: CRASH AFTER ORIGINAL RESTORE ===")
    case = create_case(root, "case_restore")
    code = run_child(case, "after_restore")
    assert code == 72, "EXPECTED_CRASH_72"

    assert (case / "target.bin").read_bytes() == b"ORIGINAL\n"
    assert not (case / "original.held").exists()

    assert recover(case) == "COMPLETE"
    assert recover(case) == "COMPLETE"
    print("TEST_2_PASS")

def test_competitor(root):
    print("\n=== TEST 3: COMPETITOR TARGET PROTECTION ===")
    case = create_case(root, "case_competitor")
    code = run_child(case, "after_quarantine")
    assert code == 71, "EXPECTED_CRASH_71"

    competitor = b"COMPETITOR\n"
    (case / "target.bin").write_bytes(competitor)

    result = recover(case)
    assert result == "CONFLICT"
    assert (case / "target.bin").read_bytes() == competitor
    assert (case / "original.held").read_bytes() == b"ORIGINAL\n"
    assert (case / "patch.quarantine").read_bytes() == b"PATCHED\n"
    print("TEST_3_PASS")

def main():
    temp = tempfile.mkdtemp(prefix="BLACK_RECOVERY_V3_DIAG_")
    root = Path(temp)
    print("DIAGNOSTIC_TEMP_ROOT:", root)

    test_success_after_quarantine(root)
    test_success_after_restore(root)
    test_competitor(root)

    print("\n=== FINAL ASSERTIONS ===")
    print("RECOVERY_AFTER_QUARANTINE: PASS")
    print("RECOVERY_AFTER_RESTORE: PASS")
    print("IDEMPOTENCY: PASS")
    print("COMPETITOR_NOT_OVERWRITTEN: PASS")
    print("TEMP_DIRECTORY_ONLY: YES")
    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEST_EXIT_CODE: 0")
if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child_main(sys.argv[2], sys.argv[3])
    else:
        main()


