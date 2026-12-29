import ast
import hashlib
import os
import shutil
import sys
from pathlib import Path

module = Path(sys.argv[1])
backup = Path(sys.argv[2])

source = module.read_text(encoding="utf-8-sig")
tree = ast.parse(source)

journal_class = next(
    n for n in tree.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)

methods = {
    n.name: n
    for n in journal_class.body
    if isinstance(n, ast.FunctionDef)
}

required = {"__init__", "create", "update"}
if not required.issubset(methods):
    raise SystemExit("EXPECTED METHODS NOT FOUND")

if "import msvcrt" in source or "_exclusive_transaction_lock" in source:
    raise SystemExit("LOCK PATCH APPEARS TO BE ALREADY PRESENT")

create_code = '''    def create(
        self,
        entries: list[dict[str, Any]],
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(entries, list) or not all(
            isinstance(item, dict) for item in entries
        ):
            raise JournalError("entries must be a list of objects")
        if metadata is not None and not isinstance(metadata, dict):
            raise JournalError("metadata must be an object")

        with self._exclusive_transaction_lock():
            self._reject_reparse(self.directory)
            if self.directory.exists():
                raise JournalError("Transaction directory already exists")

            self._prepare_directory()
            now = time.time_ns()
            payload = {
                "version": self.VERSION,
                "transaction_id": self.transaction_id,
                "state": "PREPARED",
                "created_ns": now,
                "updated_ns": now,
                "entries": entries,
                "metadata": metadata or {},
            }
            document = self._seal(payload)
            self._atomic_write(document)
            return document
'''

update_code = '''    def update(
        self,
        state: str,
        entries: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(state, str) or state not in self.STATES:
            raise JournalError("Invalid target state")

        with self._exclusive_transaction_lock():
            # Read the current manifest only after acquiring the lock.
            current = self.load()
            old_state = current["state"]

            if state not in self.TRANSITIONS[old_state]:
                raise JournalError(
                    f"Illegal transition: {old_state} -> {state}"
                )

            new_entries = current["entries"] if entries is None else entries
            new_metadata = (
                current["metadata"] if metadata is None else metadata
            )

            if not isinstance(new_entries, list) or not all(
                isinstance(item, dict) for item in new_entries
            ):
                raise JournalError("entries must be a list of objects")
            if not isinstance(new_metadata, dict):
                raise JournalError("metadata must be an object")

            payload = {
                key: current[key]
                for key in ("version", "transaction_id", "created_ns")
            }
            payload.update({
                "state": state,
                "updated_ns": time.time_ns(),
                "entries": new_entries,
                "metadata": new_metadata,
            })

            document = self._seal(payload)
            self._atomic_write(document)
            return document
'''

lock_code = '''    @contextmanager
    def _exclusive_transaction_lock(self):
        # The lock file is persistent. Do not unlink it after releasing
        # the lock: other processes may already have it open.
        self.root.mkdir(parents=True, exist_ok=True)
        self._reject_reparse(self.root)

        lock_path = self.root / f".{self.transaction_id}.lock"
        self._reject_reparse(lock_path)

        key = os.path.normcase(str(lock_path))
        with self._thread_locks_guard:
            thread_lock = self._thread_locks.setdefault(
                key, threading.Lock()
            )

        with thread_lock:
            flags = os.O_RDWR | os.O_CREAT
            flags |= getattr(os, "O_BINARY", 0)
            fd = os.open(lock_path, flags, 0o600)

            try:
                self._reject_reparse(lock_path)

                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\\\\0")
                    os.fsync(fd)

                os.lseek(fd, 0, os.SEEK_SET)

                try:
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                except OSError as exc:
                    raise JournalError(
                        "Could not acquire transaction lock"
                    ) from exc

                try:
                    yield
                finally:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(fd)
'''

# Prepare replacements using AST source ranges.
lines = source.splitlines(keepends=True)

def replace_method(name, replacement):
    node = methods[name]
    start = node.lineno - 1
    end = node.end_lineno
    return (start, end, replacement.rstrip() + "\n")

edits = [
    replace_method("create", create_code),
    replace_method("update", update_code),
]

init_node = methods["__init__"]
edits.append((
    init_node.end_lineno,
    init_node.end_lineno,
    "\n" + lock_code + "\n",
))

# Add imports.
new_source = source
new_source = new_source.replace(
    "import hashlib\n",
    "import hashlib\nimport msvcrt\nimport threading\nfrom contextlib import contextmanager\n",
    1,
)

# Add class-level thread lock registry.
new_source = new_source.replace(
    '    TERMINAL = {"COMMITTED", "ROLLED_BACK"}\n',
    '    TERMINAL = {"COMMITTED", "ROLLED_BACK"}\n'
    '    _thread_locks: dict[str, threading.Lock] = {}\n'
    '    _thread_locks_guard = threading.Lock()\n',
    1,
)

# Reparse after import/class attribute additions, then apply AST edits.
tree2 = ast.parse(new_source)
journal_class2 = next(
    n for n in tree2.body
    if isinstance(n, ast.ClassDef) and n.name == "JournalStore"
)
methods2 = {
    n.name: n for n in journal_class2.body
    if isinstance(n, ast.FunctionDef)
}
lines2 = new_source.splitlines(keepends=True)

def edit_method(name, replacement):
    node = methods2[name]
    return (
        node.lineno - 1,
        node.end_lineno,
        replacement.rstrip() + "\n",
    )

edits2 = [
    edit_method("create", create_code),
    edit_method("update", update_code),
]
init2 = methods2["__init__"]
edits2.append((
    init2.end_lineno,
    init2.end_lineno,
    "\n" + lock_code + "\n",
))

for start, end, replacement in sorted(edits2, reverse=True):
    lines2[start:end] = [replacement]

patched = "".join(lines2)
ast.parse(patched)

shutil.copy2(module, backup)
module.write_text(patched, encoding="utf-8")

print("CONCURRENCY LOCK PATCH APPLIED")
print("BACKUP:", backup)
print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("PATCHED SHA256:", hashlib.sha256(module.read_bytes()).hexdigest())
