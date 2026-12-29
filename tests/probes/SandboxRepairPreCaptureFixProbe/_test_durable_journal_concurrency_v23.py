import sys
import tempfile
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

sys.path.insert(0, str(Path(sys.argv[1]).parent))
import durable_journal_v23 as journal

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "recovery"

    first = journal.JournalStore(root, "concurrency_test")
    first.create([])

    second = journal.JournalStore(root, "concurrency_test")

    barrier = threading.Barrier(2)
    original_write = journal.JournalStore._atomic_write
    results = []
    errors = []

    def synchronized_write(self, document):
        barrier.wait(timeout=10)
        return original_write(self, document)

    def update(store, state):
        try:
            store.update(state)
            results.append(state)
        except Exception as exc:
            errors.append((state, type(exc).__name__, str(exc)))

    with patch.object(
        journal.JournalStore,
        "_atomic_write",
        synchronized_write,
    ):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(update, first, "APPLYING"),
                pool.submit(update, second, "ROLLBACK_REQUIRED"),
            ]
            for future in futures:
                future.result(timeout=20)

    final_state = first.load()["state"]

    print("SUCCESSFUL UPDATES:", results)
    print("REJECTED UPDATES:", errors)
    print("FINAL STATE:", final_state)

    if len(results) == 2:
        print("CONCURRENCY RACE: BOTH WRITERS ACCEPTED")
    elif len(results) == 1:
        print("CONCURRENCY GUARD: ONE WRITER REJECTED")
    else:
        print("CONCURRENCY RESULT: NO SUCCESSFUL WRITERS")

print("CONCURRENCY DIAGNOSTIC COMPLETE")
