import ast
import difflib
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected_candidate = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"
expected_backup = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

candidate_hash = sha(candidate)
backup_hash = sha(backup)

print("CANDIDATE SHA256:", candidate_hash)
print("BACKUP SHA256:   ", backup_hash)

if candidate_hash != expected_candidate:
    raise SystemExit("STOP: candidate hash mismatch")
if backup_hash != expected_backup:
    raise SystemExit("STOP: backup hash mismatch")

old = backup.read_text(encoding="utf-8").splitlines()
new = candidate.read_text(encoding="utf-8").splitlines()

print("\n--- UNIFIED DIFF ---")
diff = list(difflib.unified_diff(
    old,
    new,
    fromfile="P0.2 backup",
    tofile="P0.3 candidate",
    lineterm="",
))
print("\n".join(diff))

old_tree = ast.parse("\n".join(old))
new_tree = ast.parse("\n".join(new))

def methods(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[item.name] = ast.dump(item, include_attributes=False)
    return result

old_methods = methods(old_tree)
new_methods = methods(new_tree)

print("\n--- METHOD CHANGE INVENTORY ---")
for name in sorted(set(old_methods) | set(new_methods)):
    status = (
        "UNCHANGED" if old_methods.get(name) == new_methods.get(name)
        else "CHANGED/ADDED"
    )
    print(name, status)

if old_methods.get("load") != new_methods.get("load"):
    raise SystemExit("STOP: load() unexpectedly changed")

changed = {
    name for name in set(old_methods) | set(new_methods)
    if old_methods.get(name) != new_methods.get(name)
}
if changed != {"create", "update"}:
    raise SystemExit(f"STOP: unexpected method changes: {changed}")

print("\nAST SYNTAX: PASS")
print("ONLY CREATE AND UPDATE METHODS CHANGED: PASS")
