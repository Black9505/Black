import ast
from pathlib import Path

probe = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe")

files = {
    "V7": probe / "repair_patch_acl_lazy_v7_experimental.py",
    "V4": probe / "repair_patch_acl_lazy_v4_localfree_experimental.py",
}

def show_function(path, names):
    source = path.read_text(encoding="utf-8-sig")
    lines = source.splitlines()
    tree = ast.parse(source)

    print(f"\n========== {path.name} ==========")

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in names:
                print(f"\n--- {node.name}: lines {node.lineno}-{node.end_lineno} ---")
                for i in range(node.lineno - 1, node.end_lineno):
                    print(f"{i + 1}: {lines[i]}")

        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name in names:
                    print(f"\n--- {node.name}.{child.name}: lines {child.lineno}-{child.end_lineno} ---")
                    for i in range(child.lineno - 1, child.end_lineno):
                        print(f"{i + 1}: {lines[i]}")

for label, path in files.items():
    if path.exists():
        show_function(
            path,
            {"_load_win32_api", "copy_owner_group_dacl"}
        )
    else:
        print("MISSING:", path)

print("\n========== MOCK EXPECTATIONS IN TESTS ==========")

test_names = [
    "test_atomic_localfree_lazy_v4.py",
    "test_localfree_lazy_v4.py",
]

for name in test_names:
    path = probe / name
    print(f"\n--- {name} ---")

    if not path.exists():
        print("MISSING")
        continue

    lines = path.read_text(encoding="utf-8-sig").splitlines()

    matches = [
        i for i, line in enumerate(lines)
        if "_load_win32_api" in line
        or "GetNamedSecurityInfoW" in line
        or "SetFileSecurityW" in line
        or "SetNamedSecurityInfoW" in line
    ]

    printed = set()
    for i in matches:
        start = max(0, i - 5)
        end = min(len(lines), i + 9)
        for n in range(start, end):
            if n not in printed:
                print(f"{n + 1}: {lines[n]}")
                printed.add(n)
        print("---")
