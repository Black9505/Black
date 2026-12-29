import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

for label, path in (("CANDIDATE", candidate), ("BACKUP", backup)):
    print(f"\n{label} EXISTS:", path.exists())
    if path.exists():
        data = path.read_bytes()
        print(f"{label} SHA256:", hashlib.sha256(data).hexdigest())

if not candidate.exists() or not backup.exists():
    raise SystemExit("STOP: candidate or backup missing")

source = candidate.read_text(encoding="utf-8")

print("\nBACKUP MATCHES CANDIDATE:", backup.read_bytes() == candidate.read_bytes())

lines = source.splitlines()
matches = [
    i for i, line in enumerate(lines)
    if "def _validate" in line
]

print("\n_VALIDATE MATCH COUNT:", len(matches))

for index in matches:
    print(f"\n--- SOURCE AROUND LINE {index + 1} ---")
    for number in range(max(0, index - 3), min(len(lines), index + 5)):
        print(f"{number + 1}: {lines[number]!r}")

print("\nCLASS DECLARATION / DECORATOR CONTEXT:")
for i, line in enumerate(lines):
    if "class JournalStore" in line:
        for j in range(i, min(len(lines), i + 12)):
            print(f"{j + 1}: {lines[j]!r}")
        break
