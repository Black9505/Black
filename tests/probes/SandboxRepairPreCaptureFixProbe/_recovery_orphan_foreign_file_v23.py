import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_orphan_foreign_file",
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
        prefix="recovery_orphan_foreign_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"
        transaction_id = "orphan_foreign_file_probe"

        store = module.JournalStore(root, transaction_id)

        original_replace = module.os.replace

        def failing_replace(source, destination):
            raise PermissionError("simulated create failure")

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

        if not store.directory.exists():
            raise AssertionError("Expected orphan directory missing")

        foreign_file = store.directory / "foreign.marker"
        foreign_content = b"DO NOT DELETE"

        foreign_file.write_bytes(foreign_content)

        print("FOREIGN FILE CREATED:", foreign_file.exists())
        print("FOREIGN FILE CONTENT:", foreign_file.read_bytes())

        retry_store = module.JournalStore(root, transaction_id)

        try:
            retry_store.create([
                {"path": "probe.txt", "before": "SAFE_OLD", "after": "SAFE_NEW"}
            ])
            print("RETRY ACCEPTED: True")
        except Exception as exc:
            print("RETRY ACCEPTED: False")
            print("RETRY ERROR:", type(exc).__name__, str(exc))

        print("FOREIGN FILE STILL EXISTS:", foreign_file.exists())
        print(
            "FOREIGN FILE CONTENT PRESERVED:",
            foreign_file.exists()
            and foreign_file.read_bytes() == foreign_content,
        )

        try:
            discovered = module.JournalStore.discover(root)
            print("DISCOVER SUCCEEDED: True")
            print("DISCOVER COUNT:", len(discovered))
        except Exception as exc:
            print("DISCOVER SUCCEEDED: False")
            print("DISCOVER ERROR:", type(exc).__name__, str(exc))

        assert foreign_file.exists()
        assert foreign_file.read_bytes() == foreign_content

    print("ORPHAN FOREIGN FILE PROBE: COMPLETE")


if __name__ == "__main__":
    main()
