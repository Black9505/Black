import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
import os

sys.path.insert(0, str(Path(sys.argv[1]).parent))
import durable_journal_v23 as journal

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "recovery"
    store = journal.JournalStore(root, "replace_failure_test")
    store.create([])

    original = store.manifest_path.read_bytes()

    try:
        with patch.object(
            journal.os,
            "replace",
            side_effect=OSError("simulated replace failure"),
        ):
            store.update("APPLYING")
    except OSError:
        print("REPLACE FAILURE: INJECTED")
    else:
        raise AssertionError("Injected replace failure was ignored")

    assert store.manifest_path.read_bytes() == original
    print("OLD MANIFEST PRESERVED: OK")

    leftovers = list(store.directory.glob(".manifest-*.tmp"))
    assert not leftovers, f"Temporary files remain: {leftovers}"
    print("TEMP FILE CLEANUP: OK")

    assert store.load()["state"] == "PREPARED"
    store.update("APPLYING")
    assert store.load()["state"] == "APPLYING"
    print("RETRY AFTER FAILURE: OK")

print("ALL REPLACE FAILURE TESTS PASSED")
