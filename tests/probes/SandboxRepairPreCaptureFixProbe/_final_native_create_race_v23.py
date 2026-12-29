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


def worker(candidate_path, root, worker_id, ready, start, output):
    module = load_module(candidate_path, f"native_worker_{worker_id}")
    ready.put(worker_id)
    start.wait()

    try:
        store = module.JournalStore(Path(root), "race_same_id")
        result = store.create([], metadata={"worker": worker_id})
        output.put(("SUCCESS", worker_id, result["state"]))
    except module.JournalError as exc:
        output.put(("REJECTED", worker_id, str(exc)))
    except Exception as exc:
        output.put(("ERROR", worker_id, type(exc).__name__, str(exc)))


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    journal = load_module(candidate, "native_create_race_final")
    ctx = multiprocessing.get_context("spawn")

    with tempfile.TemporaryDirectory(
        prefix="native_create_race_final_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = str(Path(temp) / "recovery")
        ready = ctx.Queue()
        output = ctx.Queue()
        start = ctx.Event()

        processes = [
            ctx.Process(
                target=worker,
                args=(candidate, root, worker_id, ready, start, output),
            )
            for worker_id in ("A", "B")
        ]

        try:
            for process in processes:
                process.start()

            arrived = [ready.get(timeout=30) for _ in processes]
            print("WORKERS READY:", sorted(arrived))
            start.set()

            results = [output.get(timeout=30) for _ in processes]

            for process in processes:
                process.join(timeout=15)

            if any(process.is_alive() for process in processes):
                raise AssertionError("Worker did not terminate")

            exit_codes = [process.exitcode for process in processes]
            print("WORKER EXIT CODES:", exit_codes)
            print("RESULTS:", results)

            successes = [r for r in results if r[0] == "SUCCESS"]
            rejected = [r for r in results if r[0] == "REJECTED"]
            errors = [r for r in results if r[0] == "ERROR"]

            assert len(successes) == 1, results
            assert len(rejected) == 1, results
            assert not errors, errors
            assert all(code == 0 for code in exit_codes), exit_codes

            final = journal.JournalStore(
                Path(root), "race_same_id"
            ).load()

            print("FINAL STATE:", final["state"])
            print("FINAL TRANSACTION:", final["transaction_id"])
            print("FINAL METADATA:", final["metadata"])

            assert final["state"] == "PREPARED"
            assert final["transaction_id"] == "race_same_id"

        finally:
            start.set()
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)

    print("FINAL NATIVE CREATE RACE TEST: PASSED")


if __name__ == "__main__":
    main()
