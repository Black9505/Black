import ast
import hashlib
from pathlib import Path

candidate = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.py")
backup = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p0411_before_patch.py")

source = candidate.read_text(encoding="utf-8-sig")
lines = source.splitlines()
tree = ast.parse(source)

print("CANDIDATE SHA256:", hashlib.sha256(candidate.read_bytes()).hexdigest())
print("BACKUP SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
print("AST: PASS")

def show(title, start, end):
    print(f"\n===== {title} | lines {start}-{end} =====")
    for number in range(start, min(end, len(lines)) + 1):
        print(f"{number:04d}: {lines[number - 1]}")

needles = [
    "_NATIVE_FILE_SHARE_READ",
    "_NATIVE_FILE_SHARE_WRITE",
    "_NATIVE_FILE_SHARE_DELETE",
    "_NATIVE_FILE_READ_ATTRIBUTES",
    "_NATIVE_OPEN_EXISTING",
    "_NATIVE_FILE_FLAG_OPEN_REPARSE_POINT",
    "_NATIVE_FILE_FLAG_BACKUP_SEMANTICS",
    "_NATIVE_FILE_ATTRIBUTE_DIRECTORY",
    "_NATIVE_FILE_ATTRIBUTE_REPARSE_POINT",
    "_NATIVE_INVALID_HANDLE_VALUE",
    "class _NativeByHandleFileInformation",
    "def _reject_reparse_chain",
    "def _native_exclusive_transaction_lock",
    "def _open_native_transaction_lock_fd",
    "def _reject_reparse",
    "def _exclusive_transaction_lock",
    "def _prepare_directory",
    "def create",
    "def load",
    "def discover",
]

for needle in needles:
    hits = [i + 1 for i, line in enumerate(lines) if needle in line]
    print(f"{needle}: {hits}")

for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in {
        "_reject_reparse_chain",
        "_native_exclusive_transaction_lock",
        "_open_native_transaction_lock_fd",
        "JournalStore",
    }:
        print(f"AST NODE: {node.name} lines {node.lineno}-{node.end_lineno}")

# Print declarations and native helper.
for i, line in enumerate(lines):
    if (
        "_NATIVE_FILE_SHARE_READ" in line
        or "class _NativeByHandleFileInformation" in line
        or "def _reject_reparse_chain" in line
    ):
        show("NATIVE DECLARATIONS / HELPER", max(1, i + 1), min(len(lines), i + 95))
        break

# Print JournalStore path handling and root creation.
for i, line in enumerate(lines):
    if "def _reject_reparse(path: Path)" in line:
        show("JOURNALSTORE PATH CHECK", max(1, i - 4), min(len(lines), i + 18))
        break

for i, line in enumerate(lines):
    if "def _exclusive_transaction_lock(self)" in line:
        show("LOCK PATH", max(1, i - 3), min(len(lines), i + 25))
        break

for i, line in enumerate(lines):
    if "def _prepare_directory(self)" in line:
        show("PREPARE DIRECTORY", max(1, i - 2), min(len(lines), i + 25))
        break

for i, line in enumerate(lines):
    if "def load(self)" in line:
        show("LOAD", max(1, i - 2), min(len(lines), i + 25))
        break

for i, line in enumerate(lines):
    if "def discover(" in line:
        show("DISCOVER", max(1, i - 2), min(len(lines), i + 35))
        break

print("\nSTATIC REVIEW COMPLETE")
