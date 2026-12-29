import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_discover_order_probe",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    module = load_module(str(Path(sys.argv[1]).resolve()))

    with tempfile.TemporaryDirectory(
        prefix="recovery_discover_order_",
        dir=str(Path(sys.argv[1]).resolve().parent),
    ) as temp:
        root = Path(temp) / "journals"

        valid = module.JournalStore(root, "a_valid_transaction")
        valid.create([
            {"path": "probe.txt", "before": "OLD", "after": "NEW"}
        ])

        corrupt_dir = root / "z_corrupt_transaction"
        corrupt_dir.mkdir(parents=True)

        corrupt_manifest = corrupt_dir / "manifest.json"
        corrupt_manifest.write_text(
            '{"broken":',
            encoding="utf-8",
        )

        print("VALID DIRECTORY:", valid.directory.name)
        print("CORRUPT DIRECTORY:", corrupt_dir.name)
        print(
            "SORTED DIRECTORY ORDER:",
            sorted(p.name for p in root.iterdir()),
        )

        try:
            result = module.JournalStore.discover(root)
            print("DISCOVER SUCCEEDED: True")
            print("DISCOVERED IDS:", [
                item["transaction_id"] for item in result
            ])
        except Exception as exc:
            print("DISCOVER SUCCEEDED: False")
            print("DISCOVER ERROR:", type(exc).__name__, str(exc))

        print("VALID MANIFEST STILL EXISTS:", valid.manifest_path.exists())


if __name__ == "__main__":
    main()
