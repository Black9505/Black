import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "p01_false_rollback_baseline",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    module = load_module(str(Path(sys.argv[1]).resolve()))

    with tempfile.TemporaryDirectory(
        prefix="p01_false_rollback_",
        dir=str(Path(sys.argv[1]).resolve().parent),
    ) as temp:
        base = Path(temp)
        journal_root = base / "journals"
        target_file = base / "probe.txt"

        target_file.write_text("NEW", encoding="utf-8")

        store = module.JournalStore(
            journal_root,
            "false_rollback_baseline",
        )

        created = store.create([
            {
                "path": "probe.txt",
                "before": "OLD",
                "after": "NEW",
            }
        ])

        print("INITIAL STATE:", created["state"])
        print("FILE BEFORE:", target_file.read_text(encoding="utf-8"))

        store.update("APPLYING")
        store.update("ROLLBACK_REQUIRED")

        before = store.load()
        print("STATE BEFORE FALSE ROLLBACK:", before["state"])

        result = store.update("ROLLED_BACK")

        after = store.load()
        file_content = target_file.read_text(encoding="utf-8")
        discovered = module.JournalStore.discover(journal_root)

        print("UPDATE RESULT STATE:", result["state"])
        print("RELOADED STATE:", after["state"])
        print("FILE AFTER:", file_content)
        print("DISCOVER COUNT:", len(discovered))

        print(
            "FALSE ROLLBACK REPRODUCED:",
            after["state"] == "ROLLED_BACK"
            and file_content == "NEW"
            and len(discovered) == 0,
        )


if __name__ == "__main__":
    main()
