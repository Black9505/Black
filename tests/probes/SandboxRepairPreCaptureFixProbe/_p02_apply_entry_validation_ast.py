import ast
import hashlib
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

expected = "8f49bcd41debebe85b866b6c795cb307b092f46bc80c31d3a73eae491e613c22"

original = candidate.read_bytes()
if hashlib.sha256(original).hexdigest() != expected:
    raise SystemExit("ABORT: candidate hash mismatch")
if not backup.exists() or backup.read_bytes() != original:
    raise SystemExit("ABORT: backup mismatch")

source = original.decode("utf-8")
tree = ast.parse(source)
lines = source.splitlines(keepends=True)

journal = next(
    n for n in tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)

methods = {
    n.name: n for n in journal.body
    if isinstance(n, ast.FunctionDef)
}

for name in ("_validate", "create", "update"):
    if name not in methods:
        raise SystemExit(f"ABORT: missing method {name}")

def direct_if_nodes(method):
    return [n for n in ast.walk(method) if isinstance(n, ast.If)]

def test_dump(node):
    return ast.dump(node.test, include_attributes=False)

def contains_text(node, value):
    return value in test_dump(node)

# Locate the two direct entries checks inside _validate.
validate_checks = [
    n for n in direct_if_nodes(methods["_validate"])
    if contains_text(n, "entries")
]

if len(validate_checks) != 2:
    raise SystemExit(
        f"ABORT: expected 2 direct entries checks in _validate, got {len(validate_checks)}"
    )

# Confirm these are the list/type checks, not unrelated checks.
validate_dump = " ".join(test_dump(n) for n in validate_checks)
if "document" not in validate_dump or "entries" not in validate_dump:
    raise SystemExit("ABORT: unexpected _validate checks")

# Locate create() validation.
create_checks = [
    n for n in direct_if_nodes(methods["create"])
    if contains_text(n, "entries")
]
if len(create_checks) != 1:
    raise SystemExit(
        f"ABORT: expected 1 entries check in create, got {len(create_checks)}"
    )

# Locate update() validation.
update_checks = [
    n for n in direct_if_nodes(methods["update"])
    if contains_text(n, "new_entries")
]
if len(update_checks) != 1:
    raise SystemExit(
        f"ABORT: expected 1 new_entries check in update, got {len(update_checks)}"
    )

# Ensure the two _validate checks form one contiguous source region.
validate_checks.sort(key=lambda n: n.lineno)
v_start = validate_checks[0].lineno
v_end = validate_checks[-1].end_lineno

if validate_checks[0].end_lineno >= validate_checks[1].lineno:
    raise SystemExit("ABORT: overlapping _validate checks")

# Build a minimal line-range patch.
replacements = [
    (v_start, v_end, '        cls._validate_entries(document["entries"])\n'),
    (
        create_checks[0].lineno,
        create_checks[0].end_lineno,
        '        self._validate_entries(entries)\n',
    ),
    (
        update_checks[0].lineno,
        update_checks[0].end_lineno,
        '            self._validate_entries(new_entries)\n',
    ),
]

# Reject overlapping replacements.
ordered = sorted(replacements, key=lambda item: item[0])
for previous, current in zip(ordered, ordered[1:]):
    if previous[1] >= current[0]:
        raise SystemExit("ABORT: overlapping patch ranges")

# Helper is inserted immediately before the _validate decorator.
validate_lineno = methods["_validate"].lineno
decorator_line = validate_lineno - 1
if lines[decorator_line - 1].strip() != "@classmethod":
    raise SystemExit("ABORT: unexpected _validate decorator")

helper = '''    @classmethod
    def _validate_entries(
        cls,
        entries: Any,
    ) -> list[dict[str, Any]]:
        if not isinstance(entries, list):
            raise JournalError("entries must be a list")

        seen_paths: set[str] = set()
        reserved_names = {
            "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
            "COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³",
        }

        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise JournalError(f"Entry {index} must be an object")

            if set(entry) != {"path", "before", "after"}:
                raise JournalError(
                    f"Entry {index} fields do not match schema"
                )

            raw_path = entry["path"]
            before = entry["before"]
            after = entry["after"]

            if not isinstance(raw_path, str) or not raw_path:
                raise JournalError(
                    f"Entry {index} path must be a non-empty string"
                )

            if not isinstance(before, str):
                raise JournalError(f"Entry {index} before must be a string")

            if not isinstance(after, str):
                raise JournalError(f"Entry {index} after must be a string")

            if any(ord(char) < 32 or ord(char) == 127 for char in raw_path):
                raise JournalError(
                    f"Entry {index} path contains control characters"
                )

            normalized = raw_path.replace(chr(92), "/")

            if normalized.startswith("/") or ":" in normalized:
                raise JournalError(f"Entry {index} path must be relative")

            components = normalized.split("/")

            if any(part in ("", ".", "..") for part in components):
                raise JournalError(
                    f"Entry {index} path contains an invalid component"
                )

            for component in components:
                if component.endswith((" ", ".")):
                    raise JournalError(
                        f"Entry {index} path has a trailing space or dot"
                    )

                if any(char in '<>:"|?*' for char in component):
                    raise JournalError(
                        f"Entry {index} path contains an invalid Windows character"
                    )

                stem = component.split(".", 1)[0].upper()
                if stem in reserved_names:
                    raise JournalError(
                        f"Entry {index} path uses a reserved Windows name"
                    )

            path_key = "/".join(components).casefold()
            if path_key in seen_paths:
                raise JournalError(
                    f"Entry {index} duplicates another target path"
                )
            seen_paths.add(path_key)

        return entries

'''

# Apply line replacements from bottom to top.
for start, end, replacement in sorted(
    replacements, key=lambda item: item[0], reverse=True
):
    lines[start - 1:end] = [replacement]

# Insert helper before the _validate decorator.
lines.insert(decorator_line - 1, helper)

patched = "".join(lines)
patched_tree = ast.parse(patched)

patched_journal = next(
    n for n in patched_tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)
patched_methods = {
    n.name: n for n in patched_journal.body
    if isinstance(n, ast.FunctionDef)
}

if "_validate_entries" not in patched_methods:
    raise SystemExit("ABORT: helper not found after patch")

for method_name in ("_validate", "create", "update"):
    calls = [
        n for n in ast.walk(patched_methods[method_name])
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "_validate_entries"
    ]
    if len(calls) != 1:
        raise SystemExit(
            f"ABORT: expected one validator call in {method_name}, got {len(calls)}"
        )

# Write only after every structural check passes.
candidate.write_text(patched, encoding="utf-8", newline="\n")

written = candidate.read_bytes()
ast.parse(written.decode("utf-8"))

if hashlib.sha256(backup.read_bytes()).hexdigest() != expected:
    raise SystemExit("ERROR: backup changed")

print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("PATCHED SHA256:", hashlib.sha256(written).hexdigest())
print("VALIDATOR INSERTED: PASS")
print("CREATE CALL: PASS")
print("UPDATE CALL: PASS")
print("MANIFEST LOAD VALIDATION CALL: PASS")
print("AST SYNTAX: PASS")
print("BACKUP PRESERVED: PASS")
print("P0.2 PATCH: APPLIED")
