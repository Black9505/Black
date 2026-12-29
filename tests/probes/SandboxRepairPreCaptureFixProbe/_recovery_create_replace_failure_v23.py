import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_create_replace_failure",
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
        prefix="recovery_create_replace_failure_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"
        transaction_id = "create_replace_failure_probe"

        store = module.JournalStore(root, transaction_id)

        original_replace = module.os.replace
        injected_error = "simulated os.replace failure"

        def failing_replace(source, destination):
            raise PermissionError(injected_error)

        module.os.replace = failing_replace

        try:
            try:
                store.create(
                    [{"path": "probe.txt", "before": "OLD", "after": "NEW"}]
                )
                print("FIRST CREATE ACCEPTED: True")
            except Exception as exc:
                print("FIRST CREATE ACCEPTED: False")
                print("FIRST CREATE ERROR:", type(exc).__name__, str(exc))
        finally:
            module.os.replace = original_replace

        print("DIRECTORY AFTER FAILURE:", store.directory.exists())
        print("MANIFEST AFTER FAILURE:", store.manifest_path.exists())

        if store.directory.exists():
            print(
                "DIRECTORY CONTENTS AFTER FAILURE:",
                sorted(item.name for item in store.directory.iterdir()),
            )

        retry_store = module.JournalStore(root, transaction_id)

        try:
            result = retry_store.create(
                [{"path": "probe.txt", "before": "SAFE_OLD", "after": "SAFE_NEW"}]
            )
            print("RETRY ACCEPTED: True")
            print("RETRY STATE:", result["state"])
        except Exception as exc:
            print("RETRY ACCEPTED: False")
            print("RETRY ERROR:", type(exc).__name__, str(exc))

        print("FINAL MANIFEST EXISTS:", retry_store.manifest_path.exists())

        try:
            discovered = module.JournalStore.discover(root)
            print("DISCOVER SUCCEEDED: True")
            print("DISCOVER COUNT:", len(discovered))
        except Exception as exc:
            print("DISCOVER SUCCEEDED: False")
            print("DISCOVER ERROR:", type(exc).__name__, str(exc))

    print("CREATE REPLACE FAILURE PROBE: COMPLETE")


if __name__ == "__main__":
    main()
