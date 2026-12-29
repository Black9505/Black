import ast
import difflib
import hashlib
from pathlib import Path

v10 = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v10_experimental.py")
v11 = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v11_experimental.py")

for path in (v10, v11):
    if not path.is_file():
        raise FileNotFoundError(path)

text10 = v10.read_text(encoding="utf-8-sig")
text11 = v11.read_text(encoding="utf-8-sig")

tree10 = ast.parse(text10)
tree11 = ast.parse(text11)

print("=== FILE INTEGRITY ===")
for path in (v10, v11):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"{path.name}: {digest}")

print("\n=== UNIFIED DIFF: V10 -> V11 ===")
diff = list(difflib.unified_diff(
    text10.splitlines(),
    text11.splitlines(),
    fromfile="V10",
    tofile="V11",
    lineterm="",
))
if diff:
    print("\n".join(diff))
else:
    print("NO DIFFERENCES")

def find_class(tree, name):
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise RuntimeError(f"Class not found: {name}")

def describe_methods(tree, label):
    cls = find_class(tree, "RepairPatch")
    print(f"\n=== {label}: RepairPatch METHODS ===")
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in {"apply", "_atomic_replace"}:
                print(
                    f"{node.name}: lines "
                    f"{node.lineno}-{node.end_lineno}"
                )

                for child in ast.walk(node):
                    if isinstance(child, ast.ExceptHandler):
                        typ = ast.unparse(child.type) if child.type else "bare"
                        print(
                            f"  except {typ}: line {child.lineno}"
                        )

describe_methods(tree10, "V10")
describe_methods(tree11, "V11")

print("\n=== V11 RELEVANT METHOD SOURCE ===")
cls = find_class(tree11, "RepairPatch")
lines = text11.splitlines()

for node in cls.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in {"apply", "_atomic_replace"}:
            print(f"\n--- {node.name} ({node.lineno}-{node.end_lineno}) ---")
            for number in range(node.lineno, node.end_lineno + 1):
                print(f"{number:4}: {lines[number - 1]}")

print("\n=== AUDIT STRUCTURE CHECK ===")
print("V10 AST: PASS")
print("V11 AST: PASS")
print("DIFF LINE COUNT:", len(diff))
print("RESULT: SOURCE COMPARISON COMPLETE")
