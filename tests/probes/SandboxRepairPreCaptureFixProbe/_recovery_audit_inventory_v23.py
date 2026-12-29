import ast
import sys
from pathlib import Path

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)

print("FILE:", path)
print("SYNTAX: VALID")
print()

targets = {
    "recover",
    "recovery",
    "rollback",
    "discover",
    "load",
    "update",
    "transition",
    "mark_manual_recovery",
}

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef):
        print(f"CLASS: {node.name}")

        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = item.name.lower()
                if any(token in name for token in targets):
                    print(
                        f"  METHOD: {item.name} "
                        f"LINES: {item.lineno}-{item.end_lineno}"
                    )
                    print(
                        "  SIGNATURE:",
                        ast.unparse(item.args)
                    )

print()
print("STATE REFERENCES:")

for node in ast.walk(tree):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if node.value in {
            "PREPARED",
            "APPLYING",
            "COMMITTED",
            "ROLLBACK_REQUIRED",
            "MANUAL_RECOVERY",
            "ROLLED_BACK",
        }:
            print(f"  {node.value}")

print()
print("RECOVERY INVENTORY: COMPLETE")
