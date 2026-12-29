import ast
import hashlib
from pathlib import Path

v7_path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v7_experimental.py")
v4_path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v4_localfree_experimental.py")
v8_path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v8_experimental.py")
production_path = Path(r"D:\BLACK_AI_DEV_TEAM\app\core\repair_patch.py")

expected = {
    "V7": "731ba4a2f79956da9f56fdd12c5146ecf70d226a56ae5ac6d478e7b06a2c7147",
    "V4": "0923e6e56e3ec9a47be657916061670fb6e9184a9fcaeec382a67fec07c67387",
    "PRODUCTION": "c2560e41a25ea0c1f5725b6cff43d023ecd46ab6cdeb705a1ad362a10a2f36c5",
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if v8_path.exists():
    raise SystemExit("V8 already exists; refusing to overwrite.")

for label, path in (
    ("V7", v7_path),
    ("V4", v4_path),
    ("PRODUCTION", production_path),
):
    actual = sha(path)
    print(f"{label} SHA256 BEFORE: {actual}")
    if actual.lower() != expected[label].lower():
        raise SystemExit(f"{label} hash mismatch; V8 was not created.")

source_v7 = v7_path.read_text(encoding="utf-8-sig")
source_v4 = v4_path.read_text(encoding="utf-8-sig")

tree_v7 = ast.parse(source_v7)
tree_v4 = ast.parse(source_v4)

wanted = {"_load_win32_api", "copy_owner_group_dacl"}

def get_top_level_functions(tree, source):
    result = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted:
            result[node.name] = ast.get_source_segment(source, node)
    return result

v7_functions = get_top_level_functions(tree_v7, source_v7)
v4_functions = get_top_level_functions(tree_v4, source_v4)

if set(v7_functions) != wanted:
    raise SystemExit(f"Unexpected V7 functions: {set(v7_functions)}")

if set(v4_functions) != wanted:
    raise SystemExit(f"Unexpected V4 functions: {set(v4_functions)}")

lines = source_v7.splitlines(keepends=True)

nodes = [
    node for node in tree_v7.body
    if isinstance(node, ast.FunctionDef) and node.name in wanted
]

for node in sorted(nodes, key=lambda item: item.lineno, reverse=True):
    replacement = v4_functions[node.name].rstrip() + "\n\n"
    lines[node.lineno - 1:node.end_lineno] = replacement.splitlines(keepends=True)

source_v8 = "".join(lines)

# Syntax validation before writing.
ast.parse(source_v8)
compile(source_v8, str(v8_path), "exec")

v8_path.write_text(source_v8, encoding="utf-8")

# Verify the new file and unchanged source files.
written = v8_path.read_text(encoding="utf-8")
ast.parse(written)
compile(written, str(v8_path), "exec")

print("\n=== V8 CREATION ===")
print("CREATED:", v8_path)
print("SIZE:", v8_path.stat().st_size)
print("V8 SHA256:", sha(v8_path))
print("SYNTAX:", "PASS")

print("\n=== FUNCTION ORIGIN CHECK ===")
tree_written = ast.parse(written)
functions_written = get_top_level_functions(tree_written, written)

for name in sorted(wanted):
    match = functions_written[name] == v4_functions[name]
    print(f"{name} COPIED FROM V4: {'PASS' if match else 'FAIL'}")
    if not match:
        raise SystemExit(1)

print("\n=== ORIGINAL FILE INTEGRITY ===")
for label, path in (
    ("V7", v7_path),
    ("V4", v4_path),
    ("PRODUCTION", production_path),
):
    actual = sha(path)
    match = actual.lower() == expected[label].lower()
    print(f"{label} UNCHANGED: {'PASS' if match else 'FAIL'}")
    if not match:
        raise SystemExit(1)

print("\nV8 BUILD: PASS")
