import ast
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])
expected = "8f49bcd41debebe85b866b6c795cb307b092f46bc80c31d3a73eae491e613c22"

data = candidate.read_bytes()
backup_data = backup.read_bytes()

candidate_hash = hashlib.sha256(data).hexdigest()
backup_hash = hashlib.sha256(backup_data).hexdigest()

print("CANDIDATE SHA256:", candidate_hash)
print("BACKUP SHA256:", backup_hash)
print("BACKUP BYTE MATCH:", data == backup_data)

if candidate_hash != expected:
    raise SystemExit("STOP: candidate changed unexpectedly")
if backup_hash != expected or data != backup_data:
    raise SystemExit("STOP: backup mismatch")

tree = ast.parse(data.decode("utf-8"))
journal = next(
    n for n in tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)
methods = {
    n.name: n for n in journal.body
    if isinstance(n, ast.FunctionDef)
}

for method_name in ("_validate", "create", "update"):
    method = methods[method_name]
    print(f"\n===== {method_name} =====")

    for node in ast.walk(method):
        if isinstance(node, ast.If):
            test = ast.dump(node.test, include_attributes=False)
            if "entries" in test or "new_entries" in test:
                print(
                    f"IF lines {node.lineno}-{node.end_lineno}: {test}"
                )

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                if node.func.attr in ("_validate_entries",):
                    print(
                        "EXISTING VALIDATOR CALL:",
                        node.lineno,
                        node.func.attr
                    )

print("\nAST SYNTAX: PASS")
print("CANDIDATE UNCHANGED: PASS")
print("BACKUP UNCHANGED: PASS")
