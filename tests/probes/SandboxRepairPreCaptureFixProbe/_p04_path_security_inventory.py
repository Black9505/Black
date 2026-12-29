import ast
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

source = candidate.read_text(encoding="utf-8")
actual = hashlib.sha256(candidate.read_bytes()).hexdigest()

print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

tree = ast.parse(source)

print("\n=== IMPORTS ===")
for node in ast.walk(tree):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print(ast.unparse(node))

print("\n=== JOURNALSTORE METHODS ===")
for node in tree.body:
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                print(
                    f"{item.name}: lines "
                    f"{item.lineno}-{item.end_lineno}"
                )

print("\n=== PATH / FILE SECURITY CALLS ===")

keywords = (
    "resolve", "absolute", "realpath", "commonpath",
    "relative_to", "is_relative_to", "is_symlink",
    "is_junction", "is_mount", "lstat", "stat",
    "readlink", "open", "openat", "CreateFile",
    "reparse", "hardlink", "samefile", "replace",
    "unlink", "mkdir", "rmdir", "scandir",
)

matches = []

for node in ast.walk(tree):
    if isinstance(node, ast.Call):
        name = ast.unparse(node.func)
        if any(word.casefold() in name.casefold() for word in keywords):
            matches.append((node.lineno, name))

for line, name in sorted(set(matches)):
    print(f"line {line}: {name}")

if not matches:
    print("No matching calls found.")

print("\n=== PATH-RELATED SOURCE LINES ===")

for number, line in enumerate(source.splitlines(), start=1):
    if any(word.casefold() in line.casefold() for word in keywords):
        print(f"{number}: {line.rstrip()}")

print("\n=== STATIC INVENTORY COMPLETE ===")
print("No candidate files were modified.")
