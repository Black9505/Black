import multiprocessing
import queue
import sys
import tempfile
from pathlib import Path


def create_worker(module_dir, root, barrier, output):
    sys.path.insert(0, module_dir)
    import durable_journal_v23 as journal

    store = journal.JournalStore(root, "create_race")
    barrier.wait(timeout=20)

    try:
        store.create([])
        output.put(("SUCCESS",))
    except journal.JournalError as exc:
        output.put(("REJECTED", type(exc).__name__, str(exc)))
    except Exception as exc:
        output.put(("UNEXPECTED", type(exc).__name__, str(exc)))


def main():
    module_path = Path(sys.argv[1]).resolve()
    module_dir = str(module_path.parent)

    sys.path.insert(0, module_dir)
    import durable_journal_v23 as journal

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "new_recovery_root"

        ctx = multiprocessing.get_context("spawn")
        barrier = ctx.Barrier(2)
        output = ctx.Queue()

        workers = [
            ctx.Process(
                target=create_worker,
                args=(module_dir, str(root), barrier, output),
            )
            for _ in range(2)
        ]

        for worker in workers:
            worker.start()

        for worker in workers:
            worker.join(timeout=30)
            if worker.is_alive():
                worker.terminate()
                worker.join()
                raise AssertionError("CREATE worker timed out")
            assert worker.exitcode == 0, worker.exitcode

        results = []
        for _ in range(2):
            try:
                results.append(output.get(timeout=5))
            except queue.Empty:
                raise AssertionError("Missing CREATE worker result")

        successes = sum(item[0] == "SUCCESS" for item in results)
        rejected = sum(item[0] == "REJECTED" for item in results)
        unexpected = [item for item in results if item[0] == "UNEXPECTED"]

        store = journal.JournalStore(root, "create_race")
        final = store.load()

        print("CREATE RESULTS:", results)
        print("CREATED STATE:", final["state"])

        assert not unexpected, unexpected
        assert successes == 1, results
        assert rejected == 1, results
        assert final["state"] == "PREPARED"

        print("CONCURRENT CREATE TEST: PASSED")


if __name__ == "__main__":
    main()
