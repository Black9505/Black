import ast
import hashlib
import os
import sys
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()
backup = Path(sys.argv[2]).resolve()

expected_hash = "476ba5643ace52bbb9c8f7c118c2d10f45017c392e7e0b40045392dfdc1ba474"

old = b'"ROLLBACK_REQUIRED": {"ROLLED_BACK", "MANUAL_RECOVERY"},'
new = b'"ROLLBACK_REQUIRED": {"MANUAL_RECOVERY"},'

original = candidate.read_bytes()
original_hash = hashlib.sha256(original).hexdigest()

print("CANDIDATE:", candidate)
print("ORIGINAL SHA256:", original_hash)

if original_hash != expected_hash:
    raise SystemExit("ABORT: CANDIDATE HASH DOES NOT MATCH EXPECTED BASELINE")

if backup.exists():
    raise SystemExit("ABORT: BACKUP ALREADY EXISTS; WILL NOT OVERWRITE")

if original.count(old) != 1:
    raise SystemExit("ABORT: EXPECTED EXACTLY ONE TARGET BYTE SEQUENCE")

backup.write_bytes(original)
backup_hash = hashlib.sha256(backup.read_bytes()).hexdigest()

print("BACKUP:", backup)
print("BACKUP SHA256:", backup_hash)

if backup_hash != original_hash:
    raise SystemExit("ABORT: BACKUP HASH MISMATCH")

patched = original.replace(old, new, 1)

# Validate the complete patched source before replacing the candidate.
ast.parse(patched.decode("utf-8"))

temporary = candidate.with_name(candidate.name + ".p01_tmp")

if temporary.exists():
    raise SystemExit("ABORT: TEMPORARY FILE ALREADY EXISTS")

try:
    temporary.write_bytes(patched)

    if temporary.read_bytes() != patched:
        raise RuntimeError("TEMPORARY FILE READBACK MISMATCH")

    os.replace(temporary, candidate)
except Exception:
    try:
        temporary.unlink(missing_ok=True)
    except OSError:
        pass
    raise

final_bytes = candidate.read_bytes()
final_hash = hashlib.sha256(final_bytes).hexdigest()

if final_bytes != patched:
    raise SystemExit("PATCH VERIFICATION FAILED: FINAL BYTES DIFFER")

ast.parse(final_bytes.decode("utf-8"))

if old in final_bytes:
    raise SystemExit("PATCH VERIFICATION FAILED: OLD TRANSITION STILL PRESENT")

if final_bytes.count(new) != 1:
    raise SystemExit("PATCH VERIFICATION FAILED: NEW TRANSITION COUNT IS NOT ONE")

print("FINAL SHA256:", final_hash)
print("BACKUP UNCHANGED:", backup_hash == original_hash)
print("OLD TRANSITION REMOVED: True")
print("NEW TRANSITION COUNT:", final_bytes.count(new))
print("PYTHON SYNTAX: VALID")
print("P0.1 PATCH APPLIED: True")
