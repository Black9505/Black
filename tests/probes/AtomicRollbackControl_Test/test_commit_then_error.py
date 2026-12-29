import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM\tests\AtomicRollbackControl_Test")
MODULE_PATH = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v7_experimental.py")
TARGET = ROOT / "committed_target.bin"

old_data = b"ORIGINAL_CONTENT_BEFORE_COMMIT_TEST"
new_data = b"NEW_CONTENT_AFTER_COMMITTED_REPLACE"

TARGET.write_bytes(old_data)

spec = importlib.util.spec_from_file_location(
    "repair_v7_commit_detection_test", MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

before_identity = module.RepairPatch._file_identity(TARGET)
before_hash = hashlib.sha256(TARGET.read_bytes()).hexdigest()
before_temp = set(ROOT.glob(".black_repair_*.tmp"))

real_replace = module.os.replace
state = {"called": False}

def replace_then_raise(src, dst):
    state["called"] = True
    real_replace(src, dst)
    raise OSError("TEST_ERROR_AFTER_REAL_COMMIT")

caught = None

try:
    module.os.replace = replace_then_raise
    try:
        module.RepairPatch._atomic_replace(TARGET, new_data)
    except BaseException as exc:
        caught = exc
finally:
    module.os.replace = real_replace

after_data = TARGET.read_bytes()
after_identity = module.RepairPatch._file_identity(TARGET)
after_hash = hashlib.sha256(after_data).hexdigest()
after_temp = set(ROOT.glob(".black_repair_*.tmp"))

expected_error = getattr(module, "AtomicReplaceCommittedError", None)
is_committed_error = (
    expected_error is not None and isinstance(caught, expected_error)
)

error_identity = getattr(caught, "identity", None) if caught else None

print("=== COMMIT-THEN-ERROR INJECTION ===")
print("REAL REPLACE EXECUTED:", state["called"])
print("EXCEPTION TYPE:", type(caught).__name__ if caught else None)
print("EXCEPTION:", repr(caught))

print("\n=== TARGET VERIFICATION ===")
print("NEW CONTENT PRESENT:", after_data == new_data)
print("NEW CONTENT SHA256:", after_hash)
print("IDENTITY CHANGED:", after_identity != before_identity)
print("TARGET IDENTITY:", after_identity)
print("ERROR IDENTITY:", error_identity)
print("ERROR IDENTITY MATCHES TARGET:", error_identity == after_identity)

print("\n=== CLEANUP ===")
print("TEMP FILES BEFORE:", len(before_temp))
print("TEMP FILES AFTER:", len(after_temp))
print("NO TEMP FILES LEFT:", after_temp == before_temp)

print("\n=== FINAL RESULT ===")
checks = {
    "REAL REPLACE EXECUTED": state["called"],
    "COMMITTED ERROR RECOGNIZED": is_committed_error,
    "NEW CONTENT PRESERVED": after_data == new_data,
    "TARGET IDENTITY CHANGED": after_identity != before_identity,
    "ERROR IDENTITY MATCHES TARGET": error_identity == after_identity,
    "TEMP FILE CLEANUP": after_temp == before_temp,
}
for name, result in checks.items():
    print(f"{name}: {'PASS' if result else 'FAIL'}")

passed = all(checks.values())
print("COMMIT DETECTION:", "PASS" if passed else "FAIL")

if not passed:
    raise SystemExit(1)
