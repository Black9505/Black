import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(path.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

source = path.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

wanted = {
    "__init__",
    "_reject_reparse",
    "_prepare_directory",
    "_canonical",
    "create",
    "load",
    "discover",
}

found = set()

for node in ast.walk(tree):
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
            print("\nCLASS JournalStore: lines", node.lineno, "-", node.end_lineno)

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted:
            found.add(node.name)
            print("\n" + "=" * 78)
            print("METHOD:", node.name)
            print("LINES:", node.lineno, "-", node.end_lineno)
            print("=" * 78)
            print("\n".join(source.splitlines()[node.lineno - 1:node.end_lineno]))

missing = wanted - found
print("\nMISSING METHODS:", sorted(missing))
print("SOURCE INSPECTION COMPLETE")
