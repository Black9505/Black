import ast
import hashlib
from pathlib import Path

candidate = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)
source = candidate.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

print("SOURCE_SHA256:", hashlib.sha256(candidate.read_bytes()).hexdigest())

targets = {
    "GuardedFile": {
        "__init__", "close"
    },
    "NativePathGuard": {
        "__init__", "open_file", "_open_file_locked",
        "_close_locked", "close", "_ensure_open"
    },
}

found = set()

for node in tree.body:
    if not isinstance(node, ast.ClassDef):
        continue
    if node.name not in targets:
        continue

    print("\n" + "=" * 90)
    print("CLASS:", node.name)
    print("=" * 90)

    for member in node.body:
        if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if member.name not in targets[node.name]:
            continue

        found.add((node.name, member.name))
        segment = ast.get_source_segment(source, member)

        print(
            f"\n--- {node.name}.{member.name} "
            f"(lines {member.lineno}-{member.end_lineno}) ---"
        )
        print(segment)

required = {
    (cls, method)
    for cls, methods in targets.items()
    for method in methods
}

missing = sorted(required - found)

print("\n" + "=" * 90)
print("AUDIT SUMMARY")
print("=" * 90)
print("METHODS_FOUND:", len(found))
print("METHODS_EXPECTED:", len(required))
print("MISSING_METHODS:", missing)

if missing:
    raise SystemExit(2)

print("V5_7_SOURCE_AUDIT: PASS")
