import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(path.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

lines = path.read_text(encoding="utf-8").splitlines()
tree = ast.parse("\n".join(lines))

journal = next(
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
)

targets = {"_seal", "_atomic_write", "_validate"}
for node in journal.body:
    if isinstance(node, ast.FunctionDef) and node.name in targets:
        start = node.lineno
        end = node.end_lineno
        print(f"\n===== {node.name}: lines {start}-{end} =====")
        for number in range(start, end + 1):
            print(f"{number:04d}: {lines[number - 1]}")

print("\nSEAL INSPECTION: COMPLETE")
