import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_entries_mutation_probe",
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
        prefix="recovery_entries_mutation_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        original_entries = [
            {"path": "probe.txt", "before": "ORIGINAL_OLD", "after": "ORIGINAL_NEW"}
        ]

        replacement_entries = [
            {"path": "probe.txt", "before": "ALTERED_OLD", "after": "ALTERED_NEW"}
        ]

        store = module.JournalStore(root, "entries_mutation_probe")

        created = store.create(
            original_entries,
            {"audit": "original_metadata"},
        )

        print("INITIAL STATE:", created["state"])
        print("INITIAL ENTRIES:", created["entries"])

        updated = store.update(
            "APPLYING",
            entries=replacement_entries,
        )

        print("UPDATED STATE:", updated["state"])
        print("UPDATED ENTRIES:", updated["entries"])

        reopened = module.JournalStore(root, "entries_mutation_probe")
        loaded = reopened.load()

        manifest_bytes = reopened.manifest_path.read_bytes()
        manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()

        print("REOPENED STATE:", loaded["state"])
        print("REOPENED ENTRIES:", loaded["entries"])
        print("ORIGINAL ENTRIES PRESERVED:", loaded["entries"] == original_entries)
        print("REPLACEMENT ENTRIES STORED:", loaded["entries"] == replacement_entries)
        print("MANIFEST SHA256:", manifest_hash)

        discovered = module.JournalStore.discover(root)

        print("DISCOVERED COUNT:", len(discovered))
        print(
            "DISCOVERED ENTRIES MATCH REPLACEMENT:",
            len(discovered) == 1
            and discovered[0]["entries"] == replacement_entries,
        )

        assert loaded["state"] == "APPLYING"
        assert loaded["entries"] == replacement_entries
        assert loaded["entries"] != original_entries
        assert len(discovered) == 1
        assert discovered[0]["entries"] == replacement_entries

    print("RECOVERY ENTRIES MUTATION PROBE: COMPLETE")


if __name__ == "__main__":
    main()
