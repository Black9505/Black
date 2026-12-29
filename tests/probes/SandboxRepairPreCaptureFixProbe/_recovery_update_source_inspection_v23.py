import ast
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve()
source = path.read_text(encoding="utf-8-sig")
lines = source.splitlines()
tree = ast.parse(source)

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for method in node.body:
            if isinstance(method, ast.FunctionDef) and method.name == "update":
                print(f"METHOD: JournalStore.update")
                print(f"LINES: {method.lineno}-{method.end_lineno}")
                print()
                print("SIGNATURE:")
                print(ast.unparse(method.args))
                print()
                print("SOURCE:")
                for number in range(method.lineno, method.end_lineno + 1):
                    print(f"{number:04d}: {lines[number - 1]}")
                break
        else:
            raise RuntimeError("JournalStore.update not found")
        break
else:
    raise RuntimeError("JournalStore class not found")

print()
print("UPDATE SOURCE INSPECTION: COMPLETE")
