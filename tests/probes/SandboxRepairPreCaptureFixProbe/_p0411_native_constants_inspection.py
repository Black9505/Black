import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(path.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

lines = path.read_text(encoding="utf-8-sig").splitlines()

print("\n" + "=" * 78)
print("SOURCE LINES 1-90")
print("=" * 78)

for number, line in enumerate(lines[:90], 1):
    print(f"{number:04d}: {line}")

print("\nNATIVE CONSTANTS INSPECTION COMPLETE")
