import ast
import sys
from pathlib import Path

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
lines = source.splitlines()
tree = ast.parse(source)

wanted = {
    "__init__",
    "_validate_manifest",
    "_atomic_write",
    "_exclusive_transaction_lock",
    "create",
    "load",
    "update",
    "discover",
}

ranges = []

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name in wanted:
                    ranges.append((item.lineno, item.end_lineno, item.name))

ranges.sort()

print("SOURCE:", path)
print("METHODS FOUND:", len(ranges))
print()

for start, end, name in ranges:
    print("=" * 78)
    print(f"METHOD: {name} | LINES: {start}-{end}")
    print("=" * 78)

    for number in range(start, end + 1):
        print(f"{number:04d}: {lines[number - 1]}")

print()
print("RECOVERY SOURCE INSPECTION: COMPLETE")
