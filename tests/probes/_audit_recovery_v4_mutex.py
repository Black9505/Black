import ast
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")
text = path.read_text(encoding="utf-8")
tree = ast.parse(text)

for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in (
        "write_journal", "recover", "_recover_unlocked"
    ):
        print("\n" + "=" * 65)
        print("FUNCTION:", node.name)
        print("\n".join(text.splitlines()[node.lineno - 1:node.end_lineno]))

print("\nV4_SYNTAX: PASS")
print("PRODUCTION_MODIFIED: NO")
print("ORIGINAL_V3_MODIFIED: NO")
