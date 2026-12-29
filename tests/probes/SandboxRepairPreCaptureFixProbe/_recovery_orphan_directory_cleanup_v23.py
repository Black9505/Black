import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_orphan_directory_cleanup",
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
        prefix="recovery_orphan_cleanup_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"
        transaction_id = "orphan_cleanup_probe"

        store = module.JournalStore(root, transaction_id)

        original_replace = module.os.replace

        def failing_replace(source, destination):
            raise PermissionError("simulated create replace failure")

        module.os.replace = failing_replace

        try:
            try:
                store.create([
                    {"path": "probe.txt", "before": "OLD", "after": "NEW"}
                ])
            except Exception as exc:
                print("EXPECTED CREATE ERROR:", type(exc).__name__, str(exc))
        finally:
            module.os.replace = original_replace

        print("ORPHAN DIRECTORY EXISTS:", store.directory.exists())
        print("ORPHAN MANIFEST EXISTS:", store.manifest_path.exists())

        if not store.directory.exists():
            raise AssertionError("Expected orphan directory was not created")

        contents = list(store.directory.iterdir())
        print("ORPHAN DIRECTORY CONTENTS:", [p.name for p in contents])

        if contents:
            raise AssertionError(
                "Directory is not empty; refusing to remove anything"
            )

        store.directory.rmdir()
        print("EMPTY ORPHAN DIRECTORY REMOVED: True")

        retry_store = module.JournalStore(root, transaction_id)

        result = retry_store.create([
            {"path": "probe.txt", "before": "SAFE_OLD", "after": "SAFE_NEW"}
        ])

        print("RETRY SUCCEEDED: True")
        print("RETRY STATE:", result["state"])
        print("RETRY MANIFEST EXISTS:", retry_store.manifest_path.exists())

        loaded = retry_store.load()
        print("RELOADED STATE:", loaded["state"])
        print("RELOADED ENTRIES:", loaded["entries"])

        discovered = module.JournalStore.discover(root)
        print("DISCOVER COUNT:", len(discovered))
        print(
            "DISCOVERED IDS:",
            [item["transaction_id"] for item in discovered],
        )

        assert loaded["state"] == "PREPARED"
        assert len(discovered) == 1
        assert discovered[0]["transaction_id"] == transaction_id

    print("ORPHAN DIRECTORY CLEANUP PROBE: COMPLETE")


if __name__ == "__main__":
    main()
