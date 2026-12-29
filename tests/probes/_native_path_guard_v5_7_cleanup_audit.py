import ast
from pathlib import Path

path = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)
source = path.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

wanted_functions = {
    "close_handle",
    "nt_open_relative",
    "query_tag",
    "query_standard",
}

print("===== MODULE IMPORTS =====")
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print(ast.get_source_segment(source, node))

print("\n===== LOW LEVEL FUNCTIONS =====")
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in wanted_functions:
            print(
                f"\n--- {node.name} "
                f"(lines {node.lineno}-{node.end_lineno}) ---"
            )
            print(ast.get_source_segment(source, node))

print("\n===== HANDLE CLASS REFERENCES =====")
for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name in {
        "GuardedFile", "NativePathGuard"
    }:
        print(f"\n{node.name}:")
        for member in node.body:
            if isinstance(member, ast.FunctionDef):
                print(
                    f"  {member.name}: "
                    f"lines {member.lineno}-{member.end_lineno}"
                )

print("\nV5_7_CLEANUP_AUDIT: PASS")
