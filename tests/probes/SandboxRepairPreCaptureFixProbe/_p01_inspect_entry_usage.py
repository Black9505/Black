import ast
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
candidate = Path(sys.argv[2]).resolve()

print("=== TEST FILES WITH JOURNAL ENTRY CONSTRUCTION ===")

for path in sorted(root.glob("*.py")):
    if path == candidate:
        continue

    try:
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
    except Exception:
        continue

    lines = source.splitlines()
    matches = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = []
            for key in node.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    keys.append(key.value)

            if {"path", "before", "after"}.issubset(set(keys)):
                matches.append(node)

    if matches:
        print(f"\nFILE: {path.name}")
        for node in matches:
            start = max(1, node.lineno - 2)
            end = min(len(lines), node.end_lineno + 2)
            for number in range(start, end + 1):
                print(f"{number:4}: {lines[number - 1]}")

print("\n=== CANDIDATE ENTRY VALIDATION ===")

source = candidate.read_text(encoding="utf-8")
tree = ast.parse(source)

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "_validate":
                lines = source.splitlines()
                print(f"\n_validate lines {item.lineno}-{item.end_lineno}:")
                for number in range(item.lineno, item.end_lineno + 1):
                    print(f"{number:4}: {lines[number - 1]}")

print("\nENTRY FORMAT INSPECTION COMPLETE")
