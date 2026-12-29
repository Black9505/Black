import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_state_matrix_fixed",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    paths = {
        "PREPARED": [],
        "APPLYING": ["APPLYING"],
        "COMMITTED": ["APPLYING", "COMMITTED"],
        "ROLLBACK_REQUIRED": ["ROLLBACK_REQUIRED"],
        "MANUAL_RECOVERY": ["MANUAL_RECOVERY"],
        "ROLLED_BACK": ["ROLLBACK_REQUIRED", "ROLLED_BACK"],
    }

    with tempfile.TemporaryDirectory(
        prefix="recovery_state_matrix_fixed_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        for state, transitions in paths.items():
            store = module.JournalStore(
                root,
                f"state_{state.lower()}",
            )

            store.create(
                [{"path": "probe.txt", "before": "A", "after": "B"}],
                {"test_state": state},
            )

            for target in transitions:
                store.update(target)

            actual = store.load()["state"]
            print(f"CREATED: {state} -> {actual}")
            assert actual == state

        found = module.JournalStore.discover(root)

        found_states = {
            item["state"] for item in found
        }

        expected = {
            state for state in paths
            if state not in module.JournalStore.TERMINAL
        }

        print()
        print("TERMINAL STATES:", sorted(module.JournalStore.TERMINAL))
        print("EXPECTED DISCOVER STATES:", sorted(expected))
        print("ACTUAL DISCOVER STATES:", sorted(found_states))
        print("DISCOVERED COUNT:", len(found))

        assert found_states == expected
        assert len(found) == len(expected)

        for state in paths:
            print(
                f"{state}:",
                "DISCOVERED" if state in found_states else "NOT DISCOVERED",
            )

    print()
    print("RECOVERY STATE MATRIX TEST: PASSED")


if __name__ == "__main__":
    main()
