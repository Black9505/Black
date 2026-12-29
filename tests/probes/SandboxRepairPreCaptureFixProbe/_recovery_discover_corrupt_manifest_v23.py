import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_discover_corrupt_manifest",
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
        prefix="recovery_discover_corrupt_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        valid_id = "valid_transaction"
        corrupt_id = "corrupt_transaction"

        valid_store = module.JournalStore(root, valid_id)
        valid_store.create([
            {
                "path": "valid_probe.txt",
                "before": "OLD",
                "after": "NEW",
            }
        ])

        corrupt_dir = root / corrupt_id
        corrupt_dir.mkdir(parents=True)

        corrupt_manifest = corrupt_dir / "manifest.json"
        corrupt_manifest.write_text(
            '{"version": 1, INVALID JSON',
            encoding="utf-8",
        )

        print("VALID MANIFEST EXISTS:", valid_store.manifest_path.exists())
        print("CORRUPT MANIFEST EXISTS:", corrupt_manifest.exists())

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

        print("VALID MANIFEST PRESERVED:", valid_store.manifest_path.exists())
        print("CORRUPT MANIFEST PRESERVED:", corrupt_manifest.exists())

    print("CORRUPT MANIFEST DISCOVERY PROBE: COMPLETE")


if __name__ == "__main__":
    main()
