import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_create_same_id_retry",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    with tempfile.TemporaryDirectory(
        prefix="recovery_same_id_retry_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"
        transaction_id = "same_id_retry_probe"

        store = module.JournalStore(root, transaction_id)

        invalid_entries = [
            {
                "path": "retry.txt",
                "before": "OLD",
                "after": "NEW",
                "unsupported": {1, 2, 3},
            }
        ]

        try:
            store.create(invalid_entries)
            print("FIRST CREATE ACCEPTED: True")
        except Exception as exc:
            print("FIRST CREATE ACCEPTED: False")
            print("FIRST CREATE ERROR:", type(exc).__name__, str(exc))

        print("DIRECTORY AFTER FAILURE:", store.directory.exists())
        print("MANIFEST AFTER FAILURE:", store.manifest_path.exists())

        retry_store = module.JournalStore(root, transaction_id)

        retry_entries = [
            {
                "path": "retry.txt",
                "before": "SAFE_OLD",
                "after": "SAFE_NEW",
            }
        ]

        retry_succeeded = False

        try:
            result = retry_store.create(
                retry_entries,
                {"audit": "same_id_retry"},
            )
            retry_succeeded = True
            print("SECOND CREATE ACCEPTED: True")
            print("SECOND CREATE STATE:", result["state"])
            print("SECOND CREATE ENTRIES:", result["entries"])
        except Exception as exc:
            print("SECOND CREATE ACCEPTED: False")
            print("SECOND CREATE ERROR:", type(exc).__name__, str(exc))

        print("DIRECTORY AFTER RETRY:", retry_store.directory.exists())
        print("MANIFEST AFTER RETRY:", retry_store.manifest_path.exists())

        if retry_store.manifest_path.exists():
            loaded = retry_store.load()
            print("LOADED STATE:", loaded["state"])
            print("LOADED ENTRIES:", loaded["entries"])
            print("LOADED METADATA:", loaded["metadata"])

        try:
            discovered = module.JournalStore.discover(root)
            print("DISCOVER SUCCEEDED: True")
            print("DISCOVER COUNT:", len(discovered))
            print(
                "DISCOVERED IDS:",
                [item["transaction_id"] for item in discovered],
            )
        except Exception as exc:
            print("DISCOVER SUCCEEDED: False")
            print("DISCOVER ERROR:", type(exc).__name__, str(exc))

        print("SAME ID RETRY SUCCEEDED:", retry_succeeded)

    print("SAME ID RETRY PROBE: COMPLETE")


if __name__ == "__main__":
    main()
