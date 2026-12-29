import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve()
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)

print("CANDIDATE:", path)
print("SHA256:", hashlib.sha256(path.read_bytes()).hexdigest())

wanted = {"create", "update", "_validate"}

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name in wanted:
                print(
                    f"\n=== {item.name}: "
                    f"lines {item.lineno}-{item.end_lineno} ==="
                )
                lines = source.splitlines()
                for number in range(item.lineno, item.end_lineno + 1):
                    print(f"{number:4}: {lines[number - 1]}")

print("\n=== ENTRY-RELATED CONSTANTS ===")

for node in tree.body:
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        segment = ast.get_source_segment(source, node)
        if segment and any(
            word in segment.lower()
            for word in ("entry", "path", "before", "after")
        ):
            print(segment)

print("\nP0.2 INSPECTION COMPLETE")
