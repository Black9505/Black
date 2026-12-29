import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).parent))
import durable_journal_v23 as journal

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "recovery"

    store = journal.JournalStore(root, "test_transaction_001")
    store.create([{"action": "replace", "path": "sample.txt"}])
    assert store.load()["state"] == "PREPARED"

    store.update("APPLYING")
    store.update("ROLLBACK_REQUIRED")

    active = journal.JournalStore.discover(root)
    assert len(active) == 1
    assert active[0]["state"] == "ROLLBACK_REQUIRED"

    store.update("MANUAL_RECOVERY")

    committed = journal.JournalStore(root, "test_transaction_002")
    committed.create([])
    committed.update("APPLYING")
    committed.update("COMMITTED")

    active = journal.JournalStore.discover(root)
    assert len(active) == 1
    assert active[0]["transaction_id"] == "test_transaction_001"

    try:
        committed.update("APPLYING")
    except journal.JournalError:
        pass
    else:
        raise AssertionError("Illegal transition accepted")

print("ALL BASELINE TESTS PASSED")
