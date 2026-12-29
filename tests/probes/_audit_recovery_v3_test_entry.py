import ast
import inspect
import importlib.util
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")

spec = importlib.util.spec_from_file_location("recovery_v3_entry_audit", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("V3_TEST_ENTRY_AUDIT")
print("SOURCE:", path)
print("")

print("MODULE_FUNCTIONS:")
for name, obj in vars(module).items():
    if inspect.isfunction(obj):
        print(name)

print("\nMAIN_BLOCK:")
tree = ast.parse(path.read_text(encoding="utf-8-sig"))

for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main":
        print(ast.get_source_segment(path.read_text(encoding="utf-8-sig"), node))

print("\nENTRY_POINT:")
for node in tree.body:
    if isinstance(node, ast.If):
        condition = ast.unparse(node.test)
        if "__name__" in condition:
            print(ast.get_source_segment(path.read_text(encoding="utf-8-sig"), node))

print("\nTEST_ROOT_AND_CLEANUP_REFERENCES:")
for node in ast.walk(tree):
    if isinstance(node, ast.Call):
        func = node.func
        name = (
            func.id if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute)
            else ""
        )
        if name in ("TemporaryDirectory", "mkdtemp", "rmtree", "main"):
            print(f"LINE {node.lineno}:", ast.unparse(node))

print("\nSOURCE_MODIFIED: NO")
