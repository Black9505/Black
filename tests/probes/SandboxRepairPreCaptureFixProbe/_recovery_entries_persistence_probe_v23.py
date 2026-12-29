import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_entries_persistence_probe",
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
        prefix="recovery_entries_persistence_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        suspicious_entries = [
            {"path": "..\\outside.txt", "before": "OLD", "after": "NEW"},
            {"path": "C:\\Windows\\Temp\\probe.txt", "before": 123},
            {"path": "", "after": None, "extra": {"nested": [1, 2, 3]}},
        ]

        store = module.JournalStore(root, "entries_persistence_probe")
        created = store.create(
            suspicious_entries,
            {"audit": "entries_persistence"},
        )

        print("CREATED STATE:", created["state"])

        reopened = module.JournalStore(
            root,
            "entries_persistence_probe",
        )
        loaded = reopened.load()

        print("REOPENED STATE:", loaded["state"])
        print("LOADED ENTRIES:", loaded["entries"])
        print("ENTRIES IDENTICAL:", loaded["entries"] == suspicious_entries)

        discovered = module.JournalStore.discover(root)

        print("DISCOVERED COUNT:", len(discovered))
        print(
            "DISCOVERED STATE:",
            discovered[0]["state"] if discovered else None,
        )
        print(
            "DISCOVERED ENTRIES IDENTICAL:",
            discovered[0]["entries"] == suspicious_entries
            if discovered else False,
        )

        assert loaded["entries"] == suspicious_entries
        assert len(discovered) == 1
        assert discovered[0]["entries"] == suspicious_entries

    print("RECOVERY ENTRIES PERSISTENCE PROBE: PASSED")


if __name__ == "__main__":
    main()
