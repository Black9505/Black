import ast
import inspect
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v7_experimental.py")
source = path.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if "atomic_replace" in node.name.lower() or "rollback" in node.name.lower():
            print("\n" + "=" * 70)
            print("FUNCTION:", node.name)
            print("SIGNATURE:", ast.unparse(node.args))
            print("LINES:", node.lineno, "-", node.end_lineno)
            print("-" * 70)
            print("\n".join(source.splitlines()[node.lineno - 1:node.end_lineno]))
