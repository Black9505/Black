import ast
import sys
from pathlib import Path

root = Path(sys.argv[1])

for file in sorted(root.glob("*.py")):
    try:
        source = file.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
    except Exception as exc:
        print(f"SKIP {file.name}: {type(exc).__name__}: {exc}")
        continue

    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue

        keys = []
        values = {}

        for key_node, value_node in zip(node.keys, node.values):
            if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                keys.append(key_node.value)
                values[key_node.value] = value_node

        if "path" not in keys:
            continue

        print(f"\nFILE: {file.name}")
        print(f"LINE: {node.lineno}")
        print(f"KEYS: {keys}")

        for key in ("path", "before", "after"):
            value_node = values.get(key)
            if value_node is None:
                print(f"{key}: MISSING")
            elif isinstance(value_node, ast.Constant):
                print(f"{key}: {type(value_node.value).__name__} = {value_node.value!r}")
            else:
                print(f"{key}: EXPRESSION = {ast.dump(value_node, include_attributes=False)}")

print("\nENTRY LITERAL INVENTORY COMPLETE")
