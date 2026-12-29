import ast
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if not candidate.is_file() or not backup.is_file():
    raise SystemExit("STOP: candidate or backup is missing")

if sha(candidate) != expected:
    raise SystemExit("STOP: candidate hash mismatch")

if sha(backup) != expected:
    raise SystemExit("STOP: backup hash mismatch")

source = candidate.read_text(encoding="utf-8")
tree = ast.parse(source)

if any(
    isinstance(node, ast.Import) and any(alias.name == "copy" for alias in node.names)
    for node in ast.walk(tree)
):
    raise SystemExit("STOP: copy import already exists; inspect manually")

if any(
    isinstance(node, ast.ImportFrom) and node.module == "copy"
    for node in ast.walk(tree)
):
    raise SystemExit("STOP: copy import already exists; inspect manually")

create_old = '''        self._validate_entries(entries)
        if metadata is not None and not isinstance(metadata, dict):
            raise JournalError("metadata must be an object")
'''

create_new = '''        entries_snapshot = copy.deepcopy(entries)
        metadata_snapshot = (
            {} if metadata is None else copy.deepcopy(metadata)
        )

        self._validate_entries(entries_snapshot)
        if not isinstance(metadata_snapshot, dict):
            raise JournalError("metadata must be an object")
'''

create_payload_old = '''                "entries": entries,
                "metadata": metadata or {},
'''

create_payload_new = '''                "entries": entries_snapshot,
                "metadata": metadata_snapshot,
'''

update_old = '''            new_entries = current["entries"] if entries is None else entries
            new_metadata = (
                current["metadata"] if metadata is None else metadata
            )

            self._validate_entries(new_entries)
            if not isinstance(new_metadata, dict):
                raise JournalError("metadata must be an object")
'''

update_new = '''            new_entries = copy.deepcopy(
                current["entries"] if entries is None else entries
            )
            new_metadata = copy.deepcopy(
                current["metadata"] if metadata is None else metadata
            )

            self._validate_entries(new_entries)
            if not isinstance(new_metadata, dict):
                raise JournalError("metadata must be an object")
'''

replacements = [
    (create_old, create_new, "create input snapshot"),
    (create_payload_old, create_payload_new, "create payload snapshot"),
    (update_old, update_new, "update input snapshot"),
]

for old, new, label in replacements:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"STOP: expected exactly one occurrence for {label}, found {count}"
        )

if source.count('''                "entries": new_entries,
                "metadata": new_metadata,
''') != 1:
    raise SystemExit("STOP: update payload anchor mismatch")

# Insert import copy after the module docstring and any __future__ imports.
insert_line = 0
body = tree.body

if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, (ast.Str, ast.Constant)):
    if isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        insert_line = body[0].end_lineno
    elif isinstance(body[0].value, ast.Str):
        insert_line = body[0].end_lineno

for node in body:
    if isinstance(node, ast.ImportFrom) and node.module == "__future__":
        insert_line = max(insert_line, node.end_lineno)

lines = source.splitlines(keepends=True)
insert_at = insert_line
lines.insert(insert_at, "import copy\n")
source = "".join(lines)

for old, new, label in replacements:
    source = source.replace(old, new, 1)

update_payload_old = '''                "entries": new_entries,
                "metadata": new_metadata,
'''
update_payload_new = '''                "entries": new_entries,
                "metadata": new_metadata,
'''
# The update payload already uses the isolated snapshots above.
if source.count(update_payload_old) != 1:
    raise SystemExit("STOP: update payload verification failed")

# Verify the complete patched source before writing anything.
patched_tree = ast.parse(source)

classes = [
    node for node in patched_tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
]
if len(classes) != 1:
    raise SystemExit("STOP: JournalStore class inventory mismatch")

methods = {
    node.name: node
    for node in classes[0].body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}

if not {"create", "update", "load", "_validate_entries"}.issubset(methods):
    raise SystemExit("STOP: required method inventory mismatch")

create_text = ast.get_source_segment(source, methods["create"])
update_text = ast.get_source_segment(source, methods["update"])
load_text = ast.get_source_segment(source, methods["load"])

checks = {
    "create snapshots entries": "entries_snapshot = copy.deepcopy(entries)" in create_text,
    "create snapshots metadata": "copy.deepcopy(metadata)" in create_text,
    "create validates snapshot": "self._validate_entries(entries_snapshot)" in create_text,
    "create persists snapshot": '"entries": entries_snapshot' in create_text,
    "create persists metadata snapshot": '"metadata": metadata_snapshot' in create_text,
    "update snapshots entries": "copy.deepcopy(" in update_text and 'else entries' in update_text,
    "update snapshots metadata": "copy.deepcopy(" in update_text and 'else metadata' in update_text,
    "update validates snapshot": "self._validate_entries(new_entries)" in update_text,
    "load unchanged": load_text == ast.get_source_segment(
        backup.read_text(encoding="utf-8"),
        next(
            node for node in ast.walk(ast.parse(backup.read_text(encoding="utf-8")))
            if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
            for node in node.body
            if isinstance(node, ast.FunctionDef) and node.name == "load"
        ),
    ),
}

for label, passed in checks.items():
    print(f"{label}: {'PASS' if passed else 'FAIL'}")
    if not passed:
        raise SystemExit("STOP: patched source verification failed")

candidate.write_text(source, encoding="utf-8", newline="")

print("PATCHED CANDIDATE SHA256:", sha(candidate))
print("BACKUP SHA256:", sha(backup))
print("P0.3 PATCH WRITE: PASS")
print("AST SYNTAX: PASS")
