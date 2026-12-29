import ast
from pathlib import Path

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
source = path.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

wanted = {
    "rename_by_handle_no_replace",
    "read_handle",
}

print("V3 SOURCE:", path)
print("FILE_RENAME_INFO RELATED CONSTANTS")

for line_no, line in enumerate(source.splitlines(), 1):
    if any(token in line for token in (
        "FILE_RENAME_INFO_CLASS",
        "GENERIC_READ",
        "DELETE =",
        "SHARE_ALL",
        "OPEN_EXISTING",
        "FILE_FLAG_OPEN_REPARSE_POINT",
        "INVALID_HANDLE_VALUE",
    )):
        print(f"{line_no}: {line}")

print("\nFUNCTION SOURCE")

for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in wanted:
            print(f"\n--- {node.name}, lines {node.lineno}-{node.end_lineno} ---")
            lines = source.splitlines()
            for i in range(node.lineno - 1, node.end_lineno):
                print(f"{i + 1}: {lines[i]}")

print("\nFILE_RENAME_INFO STRUCTURE REFERENCES")
for line_no, line in enumerate(source.splitlines(), 1):
    if any(token in line for token in (
        "name_offset",
        "RootDirectory",
        "FileNameLength",
        "create_string_buffer",
        "SetFileInformationByHandle",
    )):
        print(f"{line_no}: {line}")

print("\nREAD_ONLY_DIAGNOSTIC: YES")
print("SOURCE_MODIFIED: NO")
