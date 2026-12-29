import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_false_rollback_probe",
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
        prefix="recovery_false_rollback_probe_",
        dir=str(Path(candidate).parent),
    ) as temp:
        base = Path(temp)
        root = base / "journals"
        target = base / "probe.txt"

        target.write_text("NEW", encoding="utf-8")

        store = module.JournalStore(
            root,
            "false_rollback_probe",
        )

        store.create(
            [{
                "path": str(target),
                "before": "OLD",
                "after": "NEW",
            }],
            {"audit": "journal_transition_without_file_rollback"},
        )

        store.update("ROLLBACK_REQUIRED")

        print("FILE BEFORE TRANSITION:", target.read_text(encoding="utf-8"))
        print("JOURNAL BEFORE:", store.load()["state"])

        result = store.update("ROLLED_BACK")

        print("JOURNAL AFTER:", result["state"])
        print("FILE AFTER TRANSITION:", target.read_text(encoding="utf-8"))
        print("FILE STILL NEW:", target.read_text(encoding="utf-8") == "NEW")
        print("DISCOVERED COUNT:", len(module.JournalStore.discover(root)))

        assert result["state"] == "ROLLED_BACK"
        assert target.read_text(encoding="utf-8") == "NEW"
        assert len(module.JournalStore.discover(root)) == 0

    print("ROLLBACK TRANSITION SEMANTICS PROBE: COMPLETE")


if __name__ == "__main__":
    main()
