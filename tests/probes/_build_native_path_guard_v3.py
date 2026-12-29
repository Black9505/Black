import hashlib
import py_compile
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
source = root / "tests" / "_native_path_guard_v2_candidate.py"
target = root / "tests" / "_native_path_guard_v3_candidate.py"

expected_v2_hash = (
    "ac164cd2320678c63fed8e9af551862ad0af0c16"
    "abaff600aa6ed17876065cf3"
)

if not source.is_file():
    raise SystemExit("V2_SOURCE_MISSING")

if target.exists():
    raise SystemExit("V3_TARGET_ALREADY_EXISTS")

original = source.read_text(encoding="utf-8")
actual_hash = hashlib.sha256(source.read_bytes()).hexdigest()

if actual_hash != expected_v2_hash:
    raise SystemExit(
        f"V2_HASH_MISMATCH: expected={expected_v2_hash}, actual={actual_hash}"
    )

old_guarded_file = '''class GuardedFile:
    def __init__(self, handle, link_count):
        self.handle = handle
        self.link_count = link_count
        self._lock = threading.Lock()

    def close(self):
        with self._lock:
            close_handle(self.handle)
'''

new_guarded_file = '''class GuardedFile:
    def __init__(self, handle, link_count, shared_lock):
        self.handle = handle
        self.link_count = link_count
        self._lock = shared_lock

    def close(self):
        with self._lock:
            close_handle(self.handle)
'''

old_return = "            return GuardedFile(file_handle, links)"
new_return = "            return GuardedFile(file_handle, links, self._lock)"

if original.count(old_guarded_file) != 1:
    raise SystemExit(
        f"GUARDED_FILE_BLOCK_COUNT_MISMATCH: {original.count(old_guarded_file)}"
    )

if original.count(old_return) != 1:
    raise SystemExit(
        f"GUARDED_FILE_RETURN_COUNT_MISMATCH: {original.count(old_return)}"
    )

updated = original.replace(old_guarded_file, new_guarded_file, 1)
updated = updated.replace(old_return, new_return, 1)

if "self._lock = threading.Lock()" in updated:
    raise SystemExit("INDEPENDENT_GUARDED_FILE_LOCK_REMAINS")

if "return GuardedFile(file_handle, links, self._lock)" not in updated:
    raise SystemExit("SHARED_LOCK_NOT_PASSED")

if target.exists():
    raise SystemExit("V3_TARGET_APPEARED_DURING_BUILD")

target.write_text(updated, encoding="utf-8", newline="\n")

try:
    py_compile.compile(str(target), doraise=True)
except Exception:
    target.unlink(missing_ok=True)
    raise

v3_hash = hashlib.sha256(target.read_bytes()).hexdigest()

print("V3_CREATED: PASS")
print(f"V2_SHA256: {actual_hash}")
print(f"V3_SHA256: {v3_hash}")
print(f"V2_SIZE: {source.stat().st_size}")
print(f"V3_SIZE: {target.stat().st_size}")
print("SHARED_LOCK_IN_GUARDED_FILE: PASS")
print("SHARED_LOCK_PASSED_FROM_PARENT: PASS")
print("INDEPENDENT_LOCK_REMOVED: PASS")
print("PYTHON_COMPILE: PASS")
print("V2_UNCHANGED: PASS")
