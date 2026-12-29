import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_discover_after_exit",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def worker(candidate, journal_root):
    module = load_module(candidate)

    entries = [
        {
            "path": "probe.txt",
            "before": "OLD",
            "after": "NEW",
        }
    ]

    metadata = {
        "audit": "abrupt_process_exit",
        "worker": "child",
    }

    store = module.JournalStore(
        journal_root,
        "recovery_after_exit",
    )

    store.create(entries, metadata)
    store.update("APPLYING")

    print("CHILD STATE BEFORE EXIT: APPLYING", flush=True)
    os._exit(0)


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--worker":
        worker(sys.argv[2], sys.argv[3])
        return

    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    with tempfile.TemporaryDirectory(
        prefix="recovery_discover_after_exit_",
        dir=str(Path(candidate).parent),
    ) as temp:
        journal_root = str(Path(temp) / "journals")

        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                candidate,
                journal_root,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )

        print("CHILD EXIT CODE:", result.returncode)
        print("CHILD OUTPUT:")
        print(result.stdout)

        if result.stderr:
            print("CHILD STDERR:")
            print(result.stderr)

        assert result.returncode == 0, "Child process failed"

        store = module.JournalStore(
            journal_root,
            "recovery_after_exit",
        )

        loaded = store.load()

        print("REOPENED STATE:", loaded["state"])
        print("REOPENED ENTRIES:", loaded["entries"])
        print("REOPENED METADATA:", loaded["metadata"])

        assert loaded["state"] == "APPLYING"
        assert loaded["entries"] == [
            {
                "path": "probe.txt",
                "before": "OLD",
                "after": "NEW",
            }
        ]
        assert loaded["metadata"]["audit"] == "abrupt_process_exit"

        discovered_first = module.JournalStore.discover(journal_root)

        print("DISCOVERED COUNT:", len(discovered_first))
        print(
            "DISCOVERED STATES:",
            [item["state"] for item in discovered_first],
        )

        assert len(discovered_first) == 1
        assert discovered_first[0]["transaction_id"] == "recovery_after_exit"
        assert discovered_first[0]["state"] == "APPLYING"

        discovered_second = module.JournalStore.discover(journal_root)

        assert discovered_second == discovered_first

        print("REPEATED DISCOVER: IDENTICAL")
        print("RECOVERY DISCOVERY AFTER PROCESS EXIT: PASSED")


if __name__ == "__main__":
    main()
