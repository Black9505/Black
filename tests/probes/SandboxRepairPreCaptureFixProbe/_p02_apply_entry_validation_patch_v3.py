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
    raise SystemExit("ABORT: backup missing or differs from candidate")

source = original.decode("utf-8")
lines = source.splitlines(keepends=True)

signature = "    def _validate(cls, document: Any, expected_id: str) -> dict[str, Any]:"
matches = [
    i for i, line in enumerate(lines)
    if line.rstrip("\r\n") == signature
]
if len(matches) != 1:
    raise SystemExit(f"ABORT: expected one _validate signature, got {len(matches)}")

method_index = matches[0]
if method_index == 0 or lines[method_index - 1].strip() != "@classmethod":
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

lines.insert(method_index - 1, helper)
source = "".join(lines)

replacements = [
    (
        '''        if not isinstance(document["entries"], list):
            raise JournalError("entries must be a list")
        if not all(isinstance(item, dict) for item in document["entries"]):
            raise JournalError("Every entry must be an object")
''',
        '''        cls._validate_entries(document["entries"])
''',
        "manifest validation",
    ),
    (
        '''        if not isinstance(entries, list) or not all(
            isinstance(item, dict) for item in entries
        ):
            raise JournalError("entries must be a list of objects")
''',
        '''        self._validate_entries(entries)
''',
        "create validation",
    ),
    (
        '''            if not isinstance(new_entries, list) or not all(
                isinstance(item, dict) for item in new_entries
            ):
                raise JournalError("entries must be a list of objects")
''',
        '''            self._validate_entries(new_entries)
''',
        "update validation",
    ),
]

for old, new, label in replacements:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"ABORT: {label}: expected exactly one source block, got {count}"
        )
    source = source.replace(old, new, 1)

tree = ast.parse(source)
journal = next(
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
)
methods = {
    node.name: node
    for node in journal.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}

if "_validate_entries" not in methods:
    raise SystemExit("ABORT: helper missing")

for method_name in ("create", "update", "_validate"):
    method = methods.get(method_name)
    if method is None:
        raise SystemExit(f"ABORT: missing method {method_name}")

    calls = [
        node for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "_validate_entries"
    ]
    if len(calls) != 1:
        raise SystemExit(
            f"ABORT: expected one validator call in {method_name}, got {len(calls)}"
        )

# All checks completed before writing.
candidate.write_text(source, encoding="utf-8", newline="\n")

written = candidate.read_bytes()
ast.parse(written.decode("utf-8"))

print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("PATCHED SHA256:", hashlib.sha256(written).hexdigest())
print("HELPER PRESENT: PASS")
print("CREATE VALIDATION CALL: PASS")
print("UPDATE VALIDATION CALL: PASS")
print("LOAD/MANIFEST VALIDATION CALL: PASS")
print("AST SYNTAX: PASS")
print("BACKUP PRESERVED: PASS")
print("P0.2 PATCH: APPLIED")
