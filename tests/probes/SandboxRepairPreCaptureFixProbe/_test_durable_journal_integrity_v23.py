import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).parent))
import durable_journal_v23 as journal

def must_reject(label, callback):
    try:
        callback()
    except journal.JournalError:
        print(label + ": REJECTED OK")
    else:
        raise AssertionError(label + ": corrupt journal was accepted")

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "recovery"

    # 1. Checksum tampering
    a = journal.JournalStore(root, "checksum_test")
    a.create([{"action": "create", "path": "new.txt"}])
    raw = a.manifest_path.read_text(encoding="utf-8")
    a.manifest_path.write_text(
        raw.replace('"state":"PREPARED"', '"state":"APPLYING"'),
        encoding="utf-8",
    )
    must_reject("CHECKSUM TAMPERING", a.load)

    # 2. Invalid JSON
    b = journal.JournalStore(root, "json_test")
    b.create([])
    b.manifest_path.write_text("{broken-json", encoding="utf-8")
    must_reject("MALFORMED JSON", b.load)

    # 3. Missing required field
    c = journal.JournalStore(root, "schema_test")
    c.create([])
    c.manifest_path.write_text('{"version":1}', encoding="utf-8")
    must_reject("INVALID SCHEMA", c.load)

    # 4. Discovery must not silently accept a corrupt transaction
    must_reject(
        "DISCOVERY OF CORRUPT JOURNAL",
        lambda: journal.JournalStore.discover(root),
    )

print("ALL INTEGRITY TESTS PASSED")
