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

terms = (
    "open_native",
    "CreateFile",
    "GetFileInformation",
    "CloseHandle",
)

found = []

for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if any(term.lower() in node.name.lower() for term in terms):
            found.append(node.name)
            print("\n" + "=" * 78)
            print("FUNCTION:", node.name)
            print("LINES:", node.lineno, "-", node.end_lineno)
            print("=" * 78)
            print("\n".join(lines[node.lineno - 1:node.end_lineno]))

print("\n" + "=" * 78)
print("WINDOWS API CONFIGURATION AND CONSTANTS")
print("=" * 78)

for index, line in enumerate(lines, 1):
    if any(term.lower() in line.lower() for term in terms):
        start = max(1, index - 3)
        end = min(len(lines), index + 5)
        print(f"\n--- lines {start}-{end} ---")
        print("\n".join(lines[start - 1:end]))

print("\nMATCHING FUNCTIONS:", found)
print("NATIVE HANDLE INSPECTION COMPLETE")
