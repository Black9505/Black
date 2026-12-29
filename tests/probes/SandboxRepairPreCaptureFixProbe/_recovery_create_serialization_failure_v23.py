import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_create_serialization_failure_retry",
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
        prefix="recovery_create_serialization_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        bad_store = module.JournalStore(
            root,
            "serialization_failure_probe",
        )

        print("INSTANCE PATH ATTRIBUTES:")
        for key, value in vars(bad_store).items():
            if isinstance(value, Path):
                print(
                    key,
                    "=", str(value),
                    "| EXISTS:", value.exists(),
                )

        bad_entries = [
            {
                "path": "probe.txt",
                "before": "OLD",
                "after": "NEW",
                "unsupported": {1, 2, 3},
            }
        ]

        error_seen = False

        try:
            bad_store.create(bad_entries)
            print("INVALID CREATE ACCEPTED: True")
        except Exception as exc:
            error_seen = True
            print("INVALID CREATE ACCEPTED: False")
            print("CREATE ERROR:", type(exc).__name__, str(exc))

        print("ROOT EXISTS:", root.exists())

        if root.exists():
            print("ROOT CONTENTS:")
            for item in sorted(root.rglob("*")):
                print(
                    str(item.relative_to(root)),
                    "| DIRECTORY:", item.is_dir(),
                    "| FILE:", item.is_file(),
                )
        else:
            print("ROOT CONTENTS: <absent>")

        all_files = (
            [item for item in root.rglob("*") if item.is_file()]
            if root.exists()
            else []
        )

        temp_like_files = [
            item for item in all_files
            if ".tmp" in item.name.lower()
            or item.name.lower().endswith(".temp")
        ]

        print("ALL FILE COUNT:", len(all_files))
        print("TEMP-LIKE FILE COUNT:", len(temp_like_files))
        print("TEMP-LIKE FILES:", [str(p) for p in temp_like_files])

        good_store = module.JournalStore(
            root,
            "valid_transaction_probe",
        )

        good_store.create(
            [{"path": "valid.txt", "before": "A", "after": "B"}]
        )

        print("VALID TRANSACTION CREATED: True")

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

        print("SERIALIZATION ERROR OBSERVED:", error_seen)

        assert error_seen
        assert len(temp_like_files) == 0

    print("CREATE SERIALIZATION FAILURE PROBE: COMPLETE")


if __name__ == "__main__":
    main()
