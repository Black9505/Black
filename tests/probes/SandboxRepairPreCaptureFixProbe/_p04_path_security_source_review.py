import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

lines = candidate.read_text(encoding="utf-8").splitlines()

ranges = [
    ("NATIVE LOCK OPEN", 1, 190),
    ("JOURNALSTORE INIT AND REPARSE", 200, 270),
    ("ENTRY VALIDATION", 270, 355),
    ("DIRECTORY PREPARATION AND ATOMIC WRITE", 395, 440),
    ("CREATE LOAD UPDATE DISCOVER", 440, 560),
]

for title, start, end in ranges:
    print(f"\n===== {title}: {start}-{end} =====")
    for number in range(start, min(end, len(lines)) + 1):
        print(f"{number:04}: {lines[number - 1]}")

print("\nP0.4 SOURCE REVIEW COMPLETE")
print("READ ONLY: no candidate files modified")
