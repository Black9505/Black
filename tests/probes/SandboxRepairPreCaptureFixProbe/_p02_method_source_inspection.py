import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(path.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

lines = path.read_text(encoding="utf-8").splitlines()

ranges = [
    ("__init__", 211, 240),
    ("create", 439, 467),
    ("load", 468, 480),
    ("update", 481, 524),
    ("discover", 525, 570),
]

for name, start, end in ranges:
    print(f"\n===== {name}: lines {start}-{end} =====")
    for number in range(start, min(end, len(lines)) + 1):
        print(f"{number:04d}: {lines[number - 1]}")

print("\nMETHOD SOURCE INSPECTION: COMPLETE")
