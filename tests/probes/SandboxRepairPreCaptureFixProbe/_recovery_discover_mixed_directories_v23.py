import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_discover_mixed_directories",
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
        prefix="recovery_discover_mixed_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        valid_id = "valid_transaction"
        empty_id = "orphan_empty"
        foreign_id = "orphan_foreign"

        valid_store = module.JournalStore(root, valid_id)

        created = valid_store.create([
            {
                "path": "valid_probe.txt",
                "before": "OLD",
                "after": "NEW",
            }
        ])

        print("VALID JOURNAL CREATED:", created["state"])
        print("VALID MANIFEST EXISTS:", valid_store.manifest_path.exists())

        empty_dir = root / empty_id
        empty_dir.mkdir(parents=True)

        foreign_dir = root / foreign_id
        foreign_dir.mkdir(parents=True)

        foreign_file = foreign_dir / "foreign.marker"
        foreign_content = b"PRESERVE THIS FILE"
        foreign_file.write_bytes(foreign_content)

        print("EMPTY ORPHAN CREATED:", empty_dir.exists())
        print("FOREIGN ORPHAN CREATED:", foreign_file.exists())

        discovered = module.JournalStore.discover(root)

        print("DISCOVER SUCCEEDED: True")
        print("DISCOVER COUNT:", len(discovered))
        print(
            "DISCOVERED IDS:",
            [item["transaction_id"] for item in discovered],
        )
        print(
            "DISCOVERED STATES:",
            [item["state"] for item in discovered],
        )

        print("EMPTY ORPHAN STILL EXISTS:", empty_dir.exists())
        print("FOREIGN ORPHAN STILL EXISTS:", foreign_dir.exists())
        print("FOREIGN FILE STILL EXISTS:", foreign_file.exists())
        print(
            "FOREIGN CONTENT PRESERVED:",
            foreign_file.read_bytes() == foreign_content,
        )

        assert valid_store.manifest_path.exists()
        assert empty_dir.exists()
        assert foreign_file.exists()
        assert foreign_file.read_bytes() == foreign_content

        assert len(discovered) == 1
        assert discovered[0]["transaction_id"] == valid_id
        assert discovered[0]["state"] == "PREPARED"

    print("MIXED DIRECTORY DISCOVERY PROBE: COMPLETE")


if __name__ == "__main__":
    main()
