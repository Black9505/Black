import ast
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected = "8f49bcd41debebe85b866b6c795cb307b092f46bc80c31d3a73eae491e613c22"

data = candidate.read_bytes()
print("CANDIDATE SHA256:", hashlib.sha256(data).hexdigest())
print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("BACKUP MATCH:", backup.read_bytes() == data)

if hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit("STOP: candidate changed unexpectedly")

source = data.decode("utf-8")
tree = ast.parse(source)

journal = next(
    n for n in tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)

lines = source.splitlines()

for method_name in ("_validate", "create", "update"):
    method = next(
        n for n in journal.body
        if isinstance(n, ast.FunctionDef) and n.name == method_name
    )

    print(f"\n===== {method_name}: lines {method.lineno}-{method.end_lineno} =====")

    method_lines = lines[method.lineno - 1:method.end_lineno]

    for offset, line in enumerate(method_lines, method.lineno):
        if (
            "entries" in line
            or "JournalError" in line
            or "metadata" in line
            or "new_entries" in line
            or "document[" in line
        ):
            start = max(method.lineno, offset - 2)
            end = min(method.end_lineno, offset + 3)
            print(f"\n--- context {start}-{end} ---")
            for number in range(start, end + 1):
                print(f"{number}: {lines[number - 1]!r}")

print("\nAST SYNTAX: PASS")
