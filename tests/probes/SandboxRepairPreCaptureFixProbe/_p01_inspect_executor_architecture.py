import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve()
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)

print("FILE:", path)
print("SHA256:", hashlib.sha256(path.read_bytes()).hexdigest())

print("\n=== IMPORTS ===")
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print(ast.get_source_segment(source, node))

print("\n=== TOP-LEVEL CLASSES ===")
for node in tree.body:
    if isinstance(node, ast.ClassDef):
        print(f"\nCLASS {node.name}: lines {node.lineno}-{node.end_lineno}")
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                print(
                    f"  METHOD {item.name} "
                    f"lines {item.lineno}-{item.end_lineno} "
                    f"args={ast.unparse(item.args)}"
                )

print("\n=== TOP-LEVEL FUNCTIONS ===")
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        print(
            f"FUNCTION {node.name} "
            f"lines {node.lineno}-{node.end_lineno} "
            f"args={ast.unparse(node.args)}"
        )

print("\n=== FILE / PATH / RECOVERY REFERENCES ===")
needles = (
    "Path(", "open(", "read_bytes", "write_bytes",
    "read_text", "write_text", "replace(", "unlink(",
    "resolve(", "relative_to(", "is_symlink",
    "is_file(", "is_dir(", "before", "after",
    "JournalError", "ROLLBACK_REQUIRED", "ROLLED_BACK",
)

lines = source.splitlines()
for number, line in enumerate(lines, 1):
    if any(needle in line for needle in needles):
        print(f"{number:4}: {line}")

print("\nINSPECTION COMPLETE")
