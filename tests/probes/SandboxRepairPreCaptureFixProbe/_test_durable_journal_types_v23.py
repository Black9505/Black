import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).parent))
import durable_journal_v23 as journal

with tempfile.TemporaryDirectory() as temp:
    store = journal.JournalStore(
        Path(temp) / "recovery",
        "invalid_type_test",
    )
    store.create([])

    raw = store.manifest_path.read_text(encoding="utf-8")
    raw = raw.replace('"state":"PREPARED"', '"state":[]')
    store.manifest_path.write_text(raw, encoding="utf-8")

    try:
        store.load()
    except journal.JournalError:
        print("INVALID STATE TYPE: CONTROLLED REJECTION")
    except Exception as exc:
        print("INVALID STATE TYPE: UNHANDLED " + type(exc).__name__)
    else:
        raise AssertionError("Invalid state type was accepted")

print("TYPE DIAGNOSTIC COMPLETE")
