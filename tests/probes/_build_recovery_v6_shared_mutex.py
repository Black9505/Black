from pathlib import Path
import ast
import hashlib
import sys

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
V5 = ROOT / "tests" / "_repair_recovery_v5_mutex_writer.py"
V6 = ROOT / "tests" / "_repair_recovery_v6_shared_mutex.py"

if not V5.is_file():
    raise SystemExit("V5_SOURCE_NOT_FOUND")

if V6.exists():
    raise SystemExit("V6_ALREADY_EXISTS_REFUSING_TO_OVERWRITE")

source = V5.read_text(encoding="utf-8-sig")

replacements = [
    (
        'mutex_name = "Local\\\\BLACK_JOURNAL_WRITE_" + digest',
        'mutex_name = "Local\\\\BLACK_JOURNAL_TRANSACTION_" + digest',
        "writer_mutex_prefix"
    ),
    (
        'identity = str(case_path).casefold().encode("utf-8")',
        'journal_path = (case_path / "journal.json").resolve()\n'
        '    identity = str(journal_path).casefold().encode("utf-8")',
        "recovery_mutex_identity"
    ),
    (
        'mutex_name = "Local\\\\BLACK_RECOVERY_" + digest',
        'mutex_name = "Local\\\\BLACK_JOURNAL_TRANSACTION_" + digest',
        "recovery_mutex_prefix"
    ),
]

for old, new, label in replacements:
    count = source.count(old)
    print(f"{label}: MATCHES={count}")
    if count != 1:
        raise SystemExit(f"EXPECTED_EXACTLY_ONE_MATCH:{label}:{count}")
    source = source.replace(old, new, 1)

# Validate syntax before creating the output.
ast.parse(source, filename=str(V6))

# Validate both functions use the same canonical journal identity.
writer_start = source.index("def write_journal(")
writer_end = source.index("\ndef load_journal(", writer_start)
writer = source[writer_start:writer_end]

recover_start = source.index("def recover(")
recover_end = source.index("\ndef create_case(", recover_start)
recover = source[recover_start:recover_end]

checks = {
    "writer_uses_transaction_mutex":
        'BLACK_JOURNAL_TRANSACTION_' in writer,
    "recovery_uses_transaction_mutex":
        'BLACK_JOURNAL_TRANSACTION_' in recover,
    "writer_hashes_resolved_journal_path":
        'str(path).casefold().encode("utf-8")' in writer,
    "recovery_hashes_resolved_journal_path":
        'str(journal_path).casefold().encode("utf-8")' in recover,
    "recovery_uses_journal_json":
        'case_path / "journal.json"' in recover,
    "abandoned_mutex_handled":
        '0x00000080' in writer and '0x00000080' in recover,
    "recovery_holds_lock_around_transaction":
        '_recover_unlocked(case_path, failpoint)' in recover,
    "writer_uses_atomic_replace":
        'os.replace(tmp, path)' in writer,
    "writer_uses_unique_temp":
        'uuid.uuid4().hex' in writer,
}

for name, passed in checks.items():
    print(f"{name}: {'PASS' if passed else 'FAIL'}")

if not all(checks.values()):
    raise SystemExit("V6_STATIC_VALIDATION_FAILED")

# Ensure the two lock names are constructed from the same identity algorithm.
if "hashlib.sha256(identity).hexdigest()" not in writer:
    raise SystemExit("WRITER_HASH_ALGORITHM_MISMATCH")
if "hashlib.sha256(identity).hexdigest()" not in recover:
    raise SystemExit("RECOVERY_HASH_ALGORITHM_MISMATCH")

V6.write_text(source, encoding="utf-8", newline="\n")

# Re-read and validate the actual output file.
written = V6.read_text(encoding="utf-8")
ast.parse(written, filename=str(V6))

print("V5_SHA256:", hashlib.sha256(V5.read_bytes()).hexdigest())
print("V6_SHA256:", hashlib.sha256(V6.read_bytes()).hexdigest())
print("V6_SIZE:", V6.stat().st_size)
print("V6_CREATED:", V6.is_file())
print("V6_BUILD: PASS")
