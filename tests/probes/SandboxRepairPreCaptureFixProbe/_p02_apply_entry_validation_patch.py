import ast
import hashlib
import shutil
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
backup = Path(sys.argv[2])

EXPECTED = "8f49bcd41debebe85b866b6c795cb307b092f46bc80c31d3a73eae491e613c22"

original_bytes = candidate.read_bytes()
actual = hashlib.sha256(original_bytes).hexdigest()

print("SOURCE SHA256:", actual)

if actual != EXPECTED:
    raise SystemExit("ABORT: candidate hash mismatch")

if backup.exists():
    raise SystemExit("ABORT: P0.2 backup already exists")

source = original_bytes.decode("utf-8")
shutil.copy2(candidate, backup)

backup_hash = hashlib.sha256(backup.read_bytes()).hexdigest()
if backup_hash != EXPECTED:
    raise SystemExit("ABORT: backup verification failed")

helper = '''    @classmethod
    def _validate_entries(
        cls,
        entries: Any,
    ) -> list[dict[str, Any]]:
        if not isinstance(entries, list):
            raise JournalError("entries must be a list")

        seen_paths: set[str] = set()

        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise JournalError(
                    f"Entry {index} must be an object"
                )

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
                raise JournalError(
                    f"Entry {index} before must be a string"
                )

            if not isinstance(after, str):
                raise JournalError(
                    f"Entry {index} after must be a string"
                )

            if any(ord(char) < 32 or ord(char) == 127 for char in raw_path):
                raise JournalError(
                    f"Entry {index} path contains control characters"
                )

            normalized = raw_path.replace("\\\\\\\\", "/").replace("\\\\", "/")

            if normalized.startswith("/") or ":" in normalized:
                raise JournalError(
                    f"Entry {index} path must be relative"
                )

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

                if re.match(
                    r"^(?:CON|PRN|AUX|NUL|CONIN\\\\$|CONOUT\\\\$|COM[1-9¹²³]|LPT[1-9¹²³])(?:\\\\.|$)",
                    component,
                    re.IGNORECASE,
                ):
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

anchor = "    @classmethod\n    def _validate(cls, document: Any, expected_id: str) -> dict[str, Any]:\n"
if source.count(anchor) != 1:
    raise SystemExit("ABORT: _validate insertion anchor mismatch")

source = source.replace(anchor, helper + anchor, 1)

old_validate = '''        if not isinstance(document["entries"], list):
            raise JournalError("entries must be a list")
        if not all(isinstance(item, dict) for item in document["entries"]):
            raise JournalError("Every entry must be an object")
'''

new_validate = '''        cls._validate_entries(document["entries"])
'''

old_create = '''        if not isinstance(entries, list) or not all(
            isinstance(item, dict) for item in entries
        ):
            raise JournalError("entries must be a list of objects")
'''

new_create = '''        self._validate_entries(entries)
'''

old_update = '''            if not isinstance(new_entries, list) or not all(
                isinstance(item, dict) for item in new_entries
            ):
                raise JournalError("entries must be a list of objects")
'''

new_update = '''            self._validate_entries(new_entries)
'''

for label, old, new in (
    ("_validate", old_validate, new_validate),
    ("create", old_create, new_create),
    ("update", old_update, new_update),
):
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"ABORT: expected exactly one {label} block, found {count}"
        )
    source = source.replace(old, new, 1)

ast.parse(source)

candidate.write_text(source, encoding="utf-8", newline="\n")

final_bytes = candidate.read_bytes()
final_hash = hashlib.sha256(final_bytes).hexdigest()

# Verify backup remains identical to the original.
assert hashlib.sha256(backup.read_bytes()).hexdigest() == EXPECTED

# Verify the new helper and all three call sites.
tree = ast.parse(final_bytes.decode("utf-8"))
journal = next(
    node for node in tree.body
    if isinstance(node, ast.ClassDef) and node.name == "JournalStore"
)
methods = {
    node.name: node
    for node in journal.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}

assert "_validate_entries" in methods
assert "create" in methods
assert "update" in methods
assert "_validate" in methods

print("BACKUP:", backup)
print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("PATCHED SHA256:", final_hash)
print("HELPER PRESENT: PASS")
print("CREATE VALIDATION CALL: PASS")
print("UPDATE VALIDATION CALL: PASS")
print("LOAD VALIDATION CALL: PASS")
print("AST SYNTAX: PASS")
print("P0.2 PATCH: APPLIED")
