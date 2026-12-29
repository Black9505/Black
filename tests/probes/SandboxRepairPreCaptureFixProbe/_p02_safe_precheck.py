import ast
import sys
from pathlib import Path

p = Path(sys.argv[1])
source = p.read_text(encoding="utf-8")
tree = ast.parse(source)

journal = next(
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
)

methods = [
    node.name for node in journal.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
]

print("JournalStore methods:")
for name in methods:
    print(" -", name)

print("_validate exists:", "_validate" in methods)
print("P0.2 helper already exists:", "_validate_entries" in methods)
print("AST syntax: PASS")
