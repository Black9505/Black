import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_entries_schema_probe",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    cases = [
        ("VALID_ENTRY", [
            {"path": "probe.txt", "before": "OLD", "after": "NEW"}
        ]),
        ("EMPTY_ENTRIES", []),
        ("EMPTY_PATH", [
            {"path": "", "before": "OLD", "after": "NEW"}
        ]),
        ("MISSING_PATH", [
            {"before": "OLD", "after": "NEW"}
        ]),
        ("MISSING_BEFORE", [
            {"path": "probe.txt", "after": "NEW"}
        ]),
        ("MISSING_AFTER", [
            {"path": "probe.txt", "before": "OLD"}
        ]),
        ("INTEGER_PATH", [
            {"path": 123, "before": "OLD", "after": "NEW"}
        ]),
        ("INTEGER_BEFORE", [
            {"path": "probe.txt", "before": 123, "after": "NEW"}
        ]),
        ("NULL_AFTER", [
            {"path": "probe.txt", "before": "OLD", "after": None}
        ]),
        ("EXTRA_FIELD", [
            {
                "path": "probe.txt",
                "before": "OLD",
                "after": "NEW",
                "unexpected": "EXTRA",
            }
        ]),
        ("DUPLICATE_PATHS", [
            {"path": "probe.txt", "before": "OLD", "after": "NEW"},
            {"path": "probe.txt", "before": "NEW", "after": "FINAL"},
        ]),
        ("PARENT_TRAVERSAL_PATH", [
            {"path": "..\\outside.txt", "before": "OLD", "after": "NEW"}
        ]),
        ("ABSOLUTE_PATH", [
            {
                "path": "C:\\Windows\\Temp\\probe.txt",
                "before": "OLD",
                "after": "NEW",
            }
        ]),
    ]

    with tempfile.TemporaryDirectory(
        prefix="recovery_entries_schema_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        accepted = []
        rejected = []

        for index, (name, entries) in enumerate(cases):
            transaction_id = f"entries_probe_{index:02d}"

            try:
                store = module.JournalStore(root, transaction_id)
                result = store.create(
                    entries,
                    {"audit": "entries_schema_probe", "case": name},
                )

                state = result.get("state") if isinstance(result, dict) else None
                accepted.append(name)

                print(
                    f"ACCEPTED: {name}",
                    f"STATE={state}",
                )

            except Exception as exc:
                rejected.append(name)
                print(
                    f"REJECTED: {name}",
                    f"ERROR={type(exc).__name__}: {exc}",
                )

        print()
        print("TOTAL CASES:", len(cases))
        print("ACCEPTED COUNT:", len(accepted))
        print("REJECTED COUNT:", len(rejected))
        print("ACCEPTED CASES:", accepted)
        print("REJECTED CASES:", rejected)

    print("RECOVERY ENTRIES SCHEMA PROBE: COMPLETE")


if __name__ == "__main__":
    main()
