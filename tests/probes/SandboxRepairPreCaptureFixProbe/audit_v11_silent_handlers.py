import ast
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v11_experimental.py")
source = path.read_text(encoding="utf-8-sig")
lines = source.splitlines()
tree = ast.parse(source)

print("=== EXCEPTION HANDLERS WITH PASS ===")

found = 0

for node in ast.walk(tree):
    if isinstance(node, ast.ExceptHandler):
        has_pass = any(isinstance(child, ast.Pass) for child in node.body)
        if has_pass:
            found += 1
            kind = ast.unparse(node.type) if node.type else "bare"
            print(f"\nHandler: except {kind}, line {node.lineno}")
            start = max(1, node.lineno - 2)
            end = min(len(lines), node.end_lineno + 2)
            for number in range(start, end + 1):
                print(f"{number:4}: {lines[number - 1]}")

print("\n=== CLEANUP / ROLLBACK REFERENCES ===")
for number, line in enumerate(lines, 1):
    lower = line.lower()
    if any(word in lower for word in (
        "cleanup", "rollback", "temporary.unlink",
        "directory.rmdir", "target.unlink"
    )):
        print(f"{number:4}: {line}")

print("\nPASS HANDLERS FOUND:", found)
print("RESULT: READ-ONLY AUDIT COMPLETE")
