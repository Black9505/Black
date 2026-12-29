import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve()
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)

print("FILE:", path)
print("SHA256:", hashlib.sha256(path.read_bytes()).hexdigest())

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        print("\nCLASS:", node.name)

        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name in ("update", "__init__"):
                    print(
                        f"\n--- {item.name}: lines "
                        f"{item.lineno}-{item.end_lineno} ---"
                    )
                    lines = source.splitlines()
                    for number in range(item.lineno, item.end_lineno + 1):
                        print(f"{number:4}: {lines[number - 1]}")

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef):
        for item in node.body:
            if isinstance(item, ast.Assign):
                names = [
                    target.id
                    for target in item.targets
                    if isinstance(target, ast.Name)
                ]
                if any(name in ("TRANSITIONS", "STATES", "TERMINAL") for name in names):
                    print(f"\n--- {', '.join(names)}: line {item.lineno} ---")
                    print(ast.get_source_segment(source, item))

print("\nINSPECTION COMPLETE")
