import ast
import inspect
import importlib.util
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")

spec = importlib.util.spec_from_file_location("recovery_v3_audit", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("V3_RENAME_SOURCE_AUDIT")
print("SOURCE:", path)
print("")

for name, obj in vars(module).items():
    if inspect.isfunction(obj) and (
        "rename" in name.lower()
        or "recover" in name.lower()
        or "restore" in name.lower()
    ):
        print("=" * 72)
        print("FUNCTION:", name)
        try:
            print(inspect.getsource(obj))
        except Exception as exc:
            print("SOURCE_ERROR:", repr(exc))

print("=" * 72)
print("RENAME_REFERENCES:")

tree = ast.parse(path.read_text(encoding="utf-8-sig"))

for node in ast.walk(tree):
    if isinstance(node, ast.Call):
        func = node.func
        name = (
            func.id if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute)
            else ""
        )
        if "rename" in name.lower():
            print(
                f"LINE {node.lineno}:",
                ast.unparse(node)
            )

print("PRODUCTION_SOURCE_MODIFIED: NO")
print("V3_SOURCE_MODIFIED: NO")
