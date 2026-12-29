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
            if isinstance(item, ast.FunctionDef):
                if item.name in ("create", "load", "update", "discover"):
                    print(
                        f"\n--- {item.name}: "
                        f"lines {item.lineno}-{item.end_lineno} ---"
                    )
                    print("SIGNATURE:", ast.unparse(item.args))

                    if item.name == "create":
                        lines = source.splitlines()
                        for number in range(item.lineno, item.end_lineno + 1):
                            print(f"{number:4}: {lines[number - 1]}")

print("\nINSPECTION COMPLETE")
