import multiprocessing
import queue
import sys
import tempfile
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


def process_worker(module_dir, root, barrier, result_queue):
    sys.path.insert(0, module_dir)
    import durable_journal_v23 as journal

    store = journal.JournalStore(root, "process_race")
    barrier.wait(timeout=20)

    try:
        store.update("APPLYING")
        result_queue.put(("SUCCESS", "APPLYING"))
    except journal.JournalError as exc:
        result_queue.put(("REJECTED", type(exc).__name__, str(exc)))
    except Exception as exc:
        result_queue.put(("UNEXPECTED", type(exc).__name__, str(exc)))


def run_thread_test(module):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "thread_root"

        first = module.JournalStore(root, "thread_race")
        first.create([])

        second = module.JournalStore(root, "thread_race")
        barrier = threading.Barrier(2)
        results = []
        result_lock = threading.Lock()

        def worker(store):
            barrier.wait(timeout=10)
            try:
                store.update("APPLYING")
                result = ("SUCCESS",)
            except module.JournalError as exc:
                result = ("REJECTED", type(exc).__name__)
            except Exception as exc:
                result = ("UNEXPECTED", type(exc).__name__, str(exc))

            with result_lock:
                results.append(result)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(worker, first),
                pool.submit(worker, second),
            ]
            for future in futures:
                future.result(timeout=20)

        final_state = first.load()["state"]
        successes = sum(r[0] == "SUCCESS" for r in results)
        rejected = sum(r[0] == "REJECTED" for r in results)

        print("THREAD RESULTS:", results)
        print("THREAD FINAL STATE:", final_state)

        assert successes == 1, "Expected exactly one successful thread"
        assert rejected == 1, "Expected exactly one rejected thread"
        assert final_state == "APPLYING"
        print("THREAD LOCK TEST: PASSED")


def run_process_test(module_dir):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "process_root"

        sys.path.insert(0, module_dir)
        import durable_journal_v23 as journal

        first = journal.JournalStore(root, "process_race")
        first.create([])

        ctx = multiprocessing.get_context("spawn")
        barrier = ctx.Barrier(2)
        result_queue = ctx.Queue()

        processes = [
            ctx.Process(
                target=process_worker,
                args=(module_dir, str(root), barrier, result_queue),
            )
            for _ in range(2)
        ]

        for process in processes:
            process.start()

        for process in processes:
            process.join(timeout=30)

        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join()
                raise AssertionError("Worker process timed out")

            assert process.exitcode == 0, (
                f"Worker exit code: {process.exitcode}"
            )

        results = []
        for _ in range(2):
            try:
                results.append(result_queue.get(timeout=5))
            except queue.Empty:
                raise AssertionError("Missing worker result")

        final_state = first.load()["state"]
        successes = sum(r[0] == "SUCCESS" for r in results)
        rejected = sum(r[0] == "REJECTED" for r in results)
        unexpected = [r for r in results if r[0] == "UNEXPECTED"]

        print("PROCESS RESULTS:", results)
        print("PROCESS FINAL STATE:", final_state)

        assert not unexpected, f"Unexpected worker errors: {unexpected}"
        assert successes == 1, "Expected exactly one successful process"
        assert rejected == 1, "Expected exactly one rejected process"
        assert final_state == "APPLYING"
        print("PROCESS LOCK TEST: PASSED")


if __name__ == "__main__":
    module_path = Path(sys.argv[1]).resolve()
    module_dir = str(module_path.parent)
    sys.path.insert(0, module_dir)

    import durable_journal_v23 as journal

    run_thread_test(journal)
    run_process_test(module_dir)

    print("ALL CONCURRENCY LOCK TESTS PASSED")
