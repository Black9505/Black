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
lines = source.splitlines()
tree = ast.parse(source)

wanted = {
    "_exclusive_transaction_lock",
    "_native_exclusive_transaction_lock",
    "_atomic_write",
    "_prepare_directory",
}

found = set()

for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in wanted:
            found.add(node.name)
            print("\n" + "=" * 78)
            print("FUNCTION:", node.name)
            print("LINES:", node.lineno, "-", node.end_lineno)
            print("=" * 78)
            print("\n".join(lines[node.lineno - 1:node.end_lineno]))

    elif isinstance(node, ast.ClassDef):
        if "Native" in node.name or "ByHandle" in node.name:
            print("\nCLASS:", node.name, "LINES:", node.lineno, "-", node.end_lineno)
            print("\n".join(lines[node.lineno - 1:node.end_lineno]))

print("\nMISSING FUNCTIONS:", sorted(wanted - found))

print("\n" + "=" * 78)
print("IMPORTS")
print("=" * 78)

for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print(lines[node.lineno - 1])

print("\nLOCK/WRITE INSPECTION COMPLETE")
