import ast
import hashlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)

print("CANDIDATE SHA256:", hashlib.sha256(path.read_bytes()).hexdigest())

targets = {"create", "update", "load", "_validate_entries"}

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore":
        for method in node.body:
            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if method.name in targets:
                    print(f"\n--- {method.name} lines {method.lineno}-{method.end_lineno} ---")
                    print(ast.get_source_segment(source, method))

print("\nAST SYNTAX: PASS")
