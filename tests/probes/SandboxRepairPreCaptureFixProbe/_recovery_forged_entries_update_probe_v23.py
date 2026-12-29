import importlib.util
import json
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_forged_entries_update_probe",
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
        prefix="recovery_forged_entries_update_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        store = module.JournalStore(
            root,
            "forged_entries_update_probe",
        )

        original_entries = [
            {
                "path": "critical.txt",
                "before": "TRUSTED_OLD",
                "after": "TRUSTED_NEW",
            }
        ]

        forged_entries = [
            {
                "path": "critical.txt",
                "before": "FORGED_OLD",
                "after": "FORGED_NEW",
            }
        ]

        store.create(original_entries)
        store.update("APPLYING")
        store.update("ROLLBACK_REQUIRED")

        document = json.loads(
            store.manifest_path.read_text(encoding="utf-8")
        )

        payload = dict(document)
        payload.pop("checksum")
        payload["entries"] = forged_entries

        forged_document = module.JournalStore._seal(payload)

        store.manifest_path.write_text(
            json.dumps(forged_document, ensure_ascii=False),
            encoding="utf-8",
        )

        print("FORGED MANIFEST WRITTEN")
        print("FORGED ENTRIES:", forged_entries)

        before_update = store.load()
        print("LOAD ACCEPTED:", before_update["entries"] == forged_entries)

        updated = store.update("MANUAL_RECOVERY")

        print("UPDATE STATE:", updated["state"])
        print("UPDATE PRESERVED FORGED ENTRIES:",
              updated["entries"] == forged_entries)

        reopened = module.JournalStore(
            root,
            "forged_entries_update_probe",
        )
        loaded = reopened.load()

        print("REOPENED STATE:", loaded["state"])
        print("REOPENED ENTRIES:", loaded["entries"])
        print("FORGED ENTRIES STILL PRESENT:",
              loaded["entries"] == forged_entries)

        discovered = module.JournalStore.discover(root)

        print("DISCOVER COUNT:", len(discovered))
        print(
            "DISCOVER RETURNS FORGED ENTRIES:",
            len(discovered) == 1
            and discovered[0]["entries"] == forged_entries,
        )

        assert before_update["entries"] == forged_entries
        assert updated["state"] == "MANUAL_RECOVERY"
        assert updated["entries"] == forged_entries
        assert loaded["entries"] == forged_entries
        assert len(discovered) == 1
        assert discovered[0]["entries"] == forged_entries

    print("FORGED ENTRIES UPDATE PROBE: COMPLETE")


if __name__ == "__main__":
    main()
