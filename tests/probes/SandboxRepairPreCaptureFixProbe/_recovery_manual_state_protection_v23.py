import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_manual_state_protection",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    with tempfile.TemporaryDirectory(
        prefix="recovery_manual_state_protection_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        store = module.JournalStore(
            root,
            "manual_recovery_probe",
        )

        store.create(
            [{"path": "probe.txt", "before": "OLD", "after": "NEW"}],
            {"audit": "manual_recovery_protection"},
        )

        store.update("ROLLBACK_REQUIRED")
        store.update("MANUAL_RECOVERY")

        manifest = store.manifest_path
        before_hash = sha256(manifest)
        before_bytes = manifest.read_bytes()

        print("STATE BEFORE ATTACK:", store.load()["state"])

        discovered_before = module.JournalStore.discover(root)

        print("DISCOVERED BEFORE:", len(discovered_before))
        print(
            "DISCOVERED STATE:",
            discovered_before[0]["state"] if discovered_before else None,
        )

        rejected = False

        try:
            store.update("ROLLED_BACK")
        except module.JournalError as exc:
            rejected = True
            print("TRANSITION REJECTED:", type(exc).__name__)
            print("ERROR:", str(exc))

        after_hash = sha256(manifest)
        after_bytes = manifest.read_bytes()

        discovered_after = module.JournalStore.discover(root)
        final_state = store.load()["state"]

        print("STATE AFTER ATTEMPT:", final_state)
        print("DISCOVERED AFTER:", len(discovered_after))
        print(
            "DISCOVERED STATE AFTER:",
            discovered_after[0]["state"] if discovered_after else None,
        )
        print("MANIFEST HASH UNCHANGED:", before_hash == after_hash)
        print("MANIFEST BYTES UNCHANGED:", before_bytes == after_bytes)

        assert rejected
        assert final_state == "MANUAL_RECOVERY"
        assert len(discovered_before) == 1
        assert len(discovered_after) == 1
        assert discovered_after[0]["state"] == "MANUAL_RECOVERY"
        assert before_hash == after_hash
        assert before_bytes == after_bytes

    print("MANUAL RECOVERY PROTECTION TEST: PASSED")


if __name__ == "__main__":
    main()
