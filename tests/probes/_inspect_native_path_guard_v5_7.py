import ast
import hashlib
from pathlib import Path

path = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_7_candidate.py"
)

source_bytes = path.read_bytes()
print("CANDIDATE_SHA256:", hashlib.sha256(source_bytes).hexdigest().upper())

tree = ast.parse(source_bytes.decode("utf-8-sig"))

for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        print("\nIMPORT:", ast.get_source_segment(source_bytes.decode("utf-8-sig"), node))

    if isinstance(node, ast.ClassDef) and node.name == "NativePathGuard":
        print("\nCLASS:", node.name)

        for item in node.body:
            if isinstance(item, ast.FunctionDef):
                if item.name in ("__init__", "open_file", "close", "_close_locked"):
                    print(f"\n--- {node.name}.{item.name} ---")
                    print(ast.get_source_segment(
                        source_bytes.decode("utf-8-sig"), item
                    ))

print("\nINSPECTION: PASS")
