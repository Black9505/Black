import importlib.util
import multiprocessing
import sys
import tempfile
from pathlib import Path


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def holder(candidate, root, ready, release, output):
    module = load_module(candidate, "native_lock_holder")
    store = module.JournalStore(Path(root), "process_lock_final")

    try:
        with store._exclusive_transaction_lock():
            ready.set()
            if not release.wait(20):
                raise TimeoutError("Holder release timeout")
        output.put(("HOLDER_RELEASED",))
    except Exception as exc:
        output.put(("HOLDER_ERROR", type(exc).__name__, str(exc)))


def contender(candidate, root, started, acquired, output):
    module = load_module(candidate, "native_lock_contender")
    store = module.JournalStore(Path(root), "process_lock_final")

    try:
        started.set()
        with store._exclusive_transaction_lock():
            acquired.set()
            output.put(("CONTENDER_ACQUIRED",))
    except Exception as exc:
        output.put(("CONTENDER_ERROR", type(exc).__name__, str(exc)))


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    ctx = multiprocessing.get_context("spawn")

    with tempfile.TemporaryDirectory(
        prefix="native_process_lock_final_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = str(Path(temp) / "recovery")

        holder_ready = ctx.Event()
        holder_release = ctx.Event()
        contender_started = ctx.Event()
        contender_acquired = ctx.Event()
        output = ctx.Queue()

        first = ctx.Process(
            target=holder,
            args=(candidate, root, holder_ready, holder_release, output),
        )
        second = ctx.Process(
            target=contender,
            args=(candidate, root, contender_started, contender_acquired, output),
        )

        try:
            first.start()
            assert holder_ready.wait(15), "Holder did not acquire lock"
            print("HOLDER ACQUIRED: YES")

            second.start()
            assert contender_started.wait(15), "Contender did not start"
            print("CONTENDER STARTED: YES")

            acquired_early = contender_acquired.wait(1)
            print("CONTENDER ACQUIRED BEFORE RELEASE:", acquired_early)
            assert not acquired_early, "Lock was not exclusive"

            holder_release.set()

            assert contender_acquired.wait(15), (
                "Contender did not acquire lock after holder release"
            )
            print("CONTENDER ACQUIRED AFTER RELEASE: YES")

            first.join(15)
            second.join(15)

            assert not first.is_alive(), "Holder did not terminate"
            assert not second.is_alive(), "Contender did not terminate"
            assert first.exitcode == 0, first.exitcode
            assert second.exitcode == 0, second.exitcode

            results = [output.get(timeout=5), output.get(timeout=5)]
            print("RESULTS:", results)
            print("EXIT CODES:", first.exitcode, second.exitcode)

            assert ("HOLDER_RELEASED",) in results
            assert ("CONTENDER_ACQUIRED",) in results

        finally:
            holder_release.set()
            for process in (first, second):
                if process.is_alive():
                    process.terminate()
                    process.join(5)

    print("FINAL NATIVE PROCESS LOCK TEST: PASSED")


if __name__ == "__main__":
    main()
