import hashlib
import difflib
import py_compile
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
production = root / "app/core/auto_repair.py"
candidate = root / "tests/_auto_repair_registry_candidate.py"
backup = root / "data/backups/auto_repair_before_registry_20261110_225502.py"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

expected = "DB762B82DE793B3057C4EC9C8AEDAD751249AD9CA65C27AEC0828812C0AA5D9C"

print("PRODUCTION_SHA256:", sha(production))
print("BACKUP_SHA256:", sha(backup))
print("CANDIDATE_SHA256:", sha(candidate))
print("PRODUCTION_UNCHANGED:", sha(production) == expected)
print("BACKUP_VERIFIED:", sha(backup) == expected)

py_compile.compile(str(candidate), doraise=True)
print("CANDIDATE_SYNTAX: PASS")

old = production.read_text(encoding="utf-8-sig").splitlines(True)
new = candidate.read_text(encoding="utf-8-sig").splitlines(True)
diff = list(difflib.unified_diff(
    old,
    new,
    fromfile="PRODUCTION",
    tofile="CANDIDATE",
    n=4,
))

added = sum(
    1 for line in diff
    if line.startswith("+") and not line.startswith("+++")
)
removed = sum(
    1 for line in diff
    if line.startswith("-") and not line.startswith("---")
)

print("DIFF_ADDED_LINES:", added)
print("DIFF_REMOVED_LINES:", removed)
print("DIFF_HUNKS:", sum(1 for line in diff if line.startswith("@@")))

diff_path = root / "tests/_auto_repair_registry_candidate.diff"
diff_path.write_text("".join(diff), encoding="utf-8")
print("DIFF_FILE:", diff_path)

print("\n========== CANDIDATE DIFF ==========")
print("".join(diff))
