import ast
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v7_experimental.py")
source = path.read_text(encoding="utf-8-sig")
tree = ast.parse(source)
lines = source.splitlines()

print("=== IMPORTS ===")
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print(lines[node.lineno - 1])

print("\n=== RELEVANT METHODS ===")
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef):
        if node.name in {
            "_file_snapshot",
            "_file_identity",
            "_write_all",
            "_atomic_replace",
        }:
            print("\n" + "=" * 65)
            print("FUNCTION:", node.name)
            print("\n".join(lines[node.lineno - 1:node.end_lineno]))

print("\n=== CLASS DECLARATIONS ===")
for node in tree.body:
    if isinstance(node, ast.ClassDef):
        print(node.name, "line", node.lineno)
