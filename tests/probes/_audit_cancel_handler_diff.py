from pathlib import Path
import hashlib
import difflib

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
current = root / "app/main.py"
backup = root / "data/backups/main_before_cancel_fix_20261110_235855.py"

old = backup.read_text(encoding="utf-8-sig").splitlines()
new = current.read_text(encoding="utf-8-sig").splitlines()

diff = list(difflib.unified_diff(
    old, new,
    fromfile="BACKUP",
    tofile="PRODUCTION",
    lineterm=""
))

print("BACKUP_SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest().upper())
print("CURRENT_SHA256:", hashlib.sha256(current.read_bytes()).hexdigest().upper())
print("DIFF_HUNKS:", sum(x.startswith("@@") for x in diff))
print("ADDED_LINES:", sum(x.startswith("+") and not x.startswith("+++") for x in diff))
print("REMOVED_LINES:", sum(x.startswith("-") and not x.startswith("---") for x in diff))
print("\n========== DIFF ==========")
print("\n".join(diff))
