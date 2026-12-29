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


def holder(candidate, root, ready):
    module = load_module(candidate, "crash_holder_module")
    store = module.JournalStore(Path(root), "crash_release_final")

    with store._exclusive_transaction_lock():
        ready.set()
        while True:
            ready.wait(1)


def contender(candidate, root, started, acquired, output):
    module = load_module(candidate, "crash_contender_module")
    store = module.JournalStore(Path(root), "crash_release_final")

    try:
        started.set()
        with store._exclusive_transaction_lock():
            acquired.set()
            output.put(("ACQUIRED_AFTER_CRASH",))
    except Exception as exc:
        output.put(("ERROR", type(exc).__name__, str(exc)))


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    ctx = multiprocessing.get_context("spawn")

    with tempfile.TemporaryDirectory(
        prefix="native_crash_release_final_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = str(Path(temp) / "recovery")

        holder_ready = ctx.Event()
        contender_started = ctx.Event()
        contender_acquired = ctx.Event()
        output = ctx.Queue()

        first = ctx.Process(
            target=holder,
            args=(candidate, root, holder_ready),
        )
        second = ctx.Process(
            target=contender,
            args=(
                candidate,
                root,
                contender_started,
                contender_acquired,
                output,
            ),
        )

        try:
            first.start()
            assert holder_ready.wait(15), "Holder did not acquire lock"
            print("HOLDER ACQUIRED: YES")

            second.start()
            assert contender_started.wait(15), "Contender did not start"
            print("CONTENDER STARTED: YES")

            acquired_early = contender_acquired.wait(1)
            print("CONTENDER ACQUIRED BEFORE CRASH:", acquired_early)
            assert not acquired_early, "Lock was not exclusive"

            first.terminate()
            first.join(15)

            assert not first.is_alive(), "Holder did not terminate"
            print("HOLDER EXIT CODE:", first.exitcode)

            assert contender_acquired.wait(20), (
                "Contender did not acquire lock after holder termination"
            )
            print("CONTENDER ACQUIRED AFTER CRASH: YES")

            second.join(15)
            assert not second.is_alive(), "Contender did not terminate"
            assert second.exitcode == 0, second.exitcode

            result = output.get(timeout=5)
            print("CONTENDER RESULT:", result)
            print("CONTENDER EXIT CODE:", second.exitcode)

            assert result == ("ACQUIRED_AFTER_CRASH",)

        finally:
            if first.is_alive():
                first.terminate()
                first.join(5)
            if second.is_alive():
                second.terminate()
                second.join(5)

    print("FINAL NATIVE CRASH RELEASE TEST: PASSED")


if __name__ == "__main__":
    main()
