import multiprocessing
import queue
import sys
import tempfile
from pathlib import Path


def holder(module_dir, root, acquired, release):
    sys.path.insert(0, module_dir)
    import durable_journal_v23 as journal

    store = journal.JournalStore(root, "crash_lock")

    with store._exclusive_transaction_lock():
        acquired.set()
        release.wait()


def contender(module_dir, root, output):
    sys.path.insert(0, module_dir)
    import durable_journal_v23 as journal

    store = journal.JournalStore(root, "crash_lock")

    try:
        with store._exclusive_transaction_lock():
            output.put(("ACQUIRED",))
    except Exception as exc:
        output.put(("ERROR", type(exc).__name__, str(exc)))


def main():
    module_path = Path(sys.argv[1]).resolve()
    module_dir = str(module_path.parent)
    ctx = multiprocessing.get_context("spawn")

    with tempfile.TemporaryDirectory() as temp:
        root = str(Path(temp) / "recovery")
        acquired = ctx.Event()
        release = ctx.Event()
        output = ctx.Queue()

        first = ctx.Process(
            target=holder,
            args=(module_dir, root, acquired, release),
        )
        first.start()

        if not acquired.wait(timeout=15):
            first.terminate()
            first.join()
            raise AssertionError("Holder did not acquire lock")

        print("FIRST PROCESS: LOCK ACQUIRED")

        first.terminate()
        first.join(timeout=15)

        if first.is_alive():
            first.kill()
            first.join()
            raise AssertionError("Holder could not be terminated")

        print("FIRST PROCESS: TERMINATED")
        print("FIRST PROCESS EXIT CODE:", first.exitcode)

        second = ctx.Process(
            target=contender,
            args=(module_dir, root, output),
        )
        second.start()
        second.join(timeout=20)

        if second.is_alive():
            second.terminate()
            second.join()
            raise AssertionError("Contender timed out after holder termination")

        assert second.exitcode == 0, second.exitcode

        try:
            result = output.get(timeout=5)
        except queue.Empty:
            raise AssertionError("Contender returned no result")

        print("SECOND PROCESS RESULT:", result)

        assert result == ("ACQUIRED",), result
        print("CRASH RELEASE TEST: PASSED")


if __name__ == "__main__":
    main()
