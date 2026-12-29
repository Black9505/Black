import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_rollback_entries_mutation",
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
        prefix="recovery_rollback_entries_mutation_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        original_entries = [
            {
                "path": "critical.txt",
                "before": "SAFE_ORIGINAL",
                "after": "MODIFIED_VALUE",
            }
        ]

        replacement_entries = [
            {
                "path": "critical.txt",
                "before": "ATTACKER_VALUE",
                "after": "UNEXPECTED_VALUE",
            }
        ]

        store = module.JournalStore(
            root,
            "rollback_entries_mutation_probe",
        )

        store.create(
            original_entries,
            {"audit": "rollback_entries_mutation"},
        )

        store.update("APPLYING")

        print("STATE BEFORE ROLLBACK:", store.load()["state"])
        print("ORIGINAL RECOVERY ENTRIES:", store.load()["entries"])

        updated = store.update(
            "ROLLBACK_REQUIRED",
            entries=replacement_entries,
        )

        print("UPDATED STATE:", updated["state"])
        print("UPDATED ENTRIES:", updated["entries"])

        reopened = module.JournalStore(
            root,
            "rollback_entries_mutation_probe",
        )

        loaded = reopened.load()

        print("REOPENED STATE:", loaded["state"])
        print("REOPENED ENTRIES:", loaded["entries"])
        print(
            "ORIGINAL ENTRIES PRESERVED:",
            loaded["entries"] == original_entries,
        )
        print(
            "REPLACEMENT ENTRIES STORED:",
            loaded["entries"] == replacement_entries,
        )

        discovered = module.JournalStore.discover(root)

        print("DISCOVERED COUNT:", len(discovered))
        print(
            "DISCOVERED REPLACEMENT:",
            len(discovered) == 1
            and discovered[0]["entries"] == replacement_entries,
        )

        assert loaded["state"] == "ROLLBACK_REQUIRED"
        assert loaded["entries"] == replacement_entries
        assert loaded["entries"] != original_entries
        assert len(discovered) == 1
        assert discovered[0]["entries"] == replacement_entries

    print("ROLLBACK ENTRIES MUTATION PROBE: COMPLETE")


if __name__ == "__main__":
    main()
