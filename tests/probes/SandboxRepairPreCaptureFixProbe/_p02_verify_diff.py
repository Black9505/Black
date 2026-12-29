import ast
import difflib
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"
old_expected = "8f49bcd41debebe85b866b6c795cb307b092f46bc80c31d3a73eae491e613c22"

new_bytes = candidate.read_bytes()
old_bytes = backup.read_bytes()

new_hash = hashlib.sha256(new_bytes).hexdigest()
old_hash = hashlib.sha256(old_bytes).hexdigest()

print("CANDIDATE SHA256:", new_hash)
print("BACKUP SHA256:", old_hash)

if new_hash != expected:
    raise SystemExit("STOP: unexpected candidate hash")
if old_hash != old_expected:
    raise SystemExit("STOP: backup hash mismatch")

old_source = old_bytes.decode("utf-8").splitlines()
new_source = new_bytes.decode("utf-8").splitlines()

print("\n===== UNIFIED DIFF =====")
diff = list(difflib.unified_diff(
    old_source,
    new_source,
    fromfile="P02_BEFORE",
    tofile="P02_AFTER",
    lineterm=""
))
for line in diff:
    print(line)

tree = ast.parse(new_bytes.decode("utf-8"))
journal = next(
    n for n in tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)
methods = {
    n.name: n for n in journal.body
    if isinstance(n, ast.FunctionDef)
}

helper = methods.get("_validate_entries")
if helper is None:
    raise SystemExit("FAIL: helper missing")

for method_name in ("_validate", "create", "update"):
    calls = [
        n for n in ast.walk(methods[method_name])
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "_validate_entries"
    ]
    if len(calls) != 1:
        raise SystemExit(f"FAIL: {method_name} call count = {len(calls)}")

print("\nHELPER LINE RANGE:", helper.lineno, "-", helper.end_lineno)
print("VALIDATOR CALL COUNTS: one in each target method")
print("AST SYNTAX: PASS")
print("DIFF INSPECTION: COMPLETE")
