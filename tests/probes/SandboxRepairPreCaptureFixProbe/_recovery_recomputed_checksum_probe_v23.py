import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_recomputed_checksum_probe",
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
        prefix="recovery_recomputed_checksum_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        store = module.JournalStore(
            root,
            "recomputed_checksum_probe",
        )

        original_entries = [
            {
                "path": "important.txt",
                "before": "ORIGINAL",
                "after": "MODIFIED",
            }
        ]

        store.create(
            original_entries,
            {"audit": "checksum_recalculation"},
        )

        store.update("APPLYING")
        store.update("ROLLBACK_REQUIRED")

        manifest_path = store.manifest_path

        original_document = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        original_checksum = original_document["checksum"]

        print("ORIGINAL STATE:", original_document["state"])
        print("ORIGINAL ENTRIES:", original_document["entries"])
        print("ORIGINAL CHECKSUM:", original_checksum)

        forged_payload = dict(original_document)
        forged_payload.pop("checksum")

        forged_payload["entries"] = [
            {
                "path": "important.txt",
                "before": "FORGED_BEFORE",
                "after": "FORGED_AFTER",
            }
        ]

        forged_document = module.JournalStore._seal(forged_payload)

        manifest_path.write_text(
            json.dumps(forged_document, ensure_ascii=False),
            encoding="utf-8",
        )

        print("FORGED CHECKSUM:", forged_document["checksum"])
        print(
            "CHECKSUM CHANGED:",
            forged_document["checksum"] != original_checksum,
        )

        reopened = module.JournalStore(
            root,
            "recomputed_checksum_probe",
        )

        try:
            loaded = reopened.load()
            accepted = True

            print("FORGED MANIFEST ACCEPTED:", accepted)
            print("LOADED STATE:", loaded["state"])
            print("LOADED ENTRIES:", loaded["entries"])
            print(
                "FORGED ENTRIES PRESERVED:",
                loaded["entries"] == forged_document["entries"],
            )

        except Exception as exc:
            accepted = False
            print("FORGED MANIFEST ACCEPTED:", accepted)
            print("LOAD ERROR:", type(exc).__name__, str(exc))

        try:
            discovered = module.JournalStore.discover(root)
            print("DISCOVER COUNT:", len(discovered))
            print(
                "DISCOVER RETURNS FORGED DATA:",
                len(discovered) == 1
                and discovered[0]["entries"] == forged_document["entries"],
            )
        except Exception as exc:
            print("DISCOVER ERROR:", type(exc).__name__, str(exc))

        assert accepted, (
            "Expected checksum-valid manifest to be accepted; "
            "review implementation behavior."
        )
        assert loaded["entries"] == forged_document["entries"]

    print("RECOMPUTED CHECKSUM PROBE: COMPLETE")


if __name__ == "__main__":
    main()
