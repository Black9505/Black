import ast
import hashlib
import inspect
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec_source = candidate.read_text(encoding="utf-8")
tree = ast.parse(spec_source)

journal = next(
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
)

for node in journal.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name in {"__init__", "create", "load", "update", "discover"}:
            args = node.args
            positional = [arg.arg for arg in args.args]
            keyword_only = [arg.arg for arg in args.kwonlyargs]
            print(
                f"{node.name}: positional={positional}, "
                f"keyword_only={keyword_only}, "
                f"line={node.lineno}"
            )

print("API INSPECTION: COMPLETE")
