import ast
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve()
source = path.read_text(encoding="utf-8-sig")
lines = source.splitlines()
tree = ast.parse(source)

targets = {"_validate", "create", "_seal"}

for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in targets:
            start = node.lineno
            end = node.end_lineno

            print()
            print("=" * 72)
            print(f"METHOD: {node.name} | LINES: {start}-{end}")
            print("=" * 72)

            for number in range(start, end + 1):
                print(f"{number:04d}: {lines[number - 1]}")

print()
print("SOURCE INSPECTION COMPLETE")
