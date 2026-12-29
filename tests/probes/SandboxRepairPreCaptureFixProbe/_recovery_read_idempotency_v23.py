import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location(
        "recovery_read_idempotency",
        path,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    candidate = str(Path(sys.argv[1]).resolve())
    module = load_module(candidate)

    with tempfile.TemporaryDirectory(
        prefix="recovery_read_idempotency_",
        dir=str(Path(candidate).parent),
    ) as temp:
        root = Path(temp) / "journals"

        store = module.JournalStore(root, "rollback_required_probe")
        store.create(
            [{"path": "probe.txt", "before": "OLD", "after": "NEW"}],
            {"audit": "read_idempotency"},
        )
        store.update("ROLLBACK_REQUIRED")

        manifest = store.manifest_path
        before_hash = digest(manifest)
        before_bytes = manifest.read_bytes()

        for index in range(5):
            loaded = store.load()
            discovered = module.JournalStore.discover(root)

            assert loaded["state"] == "ROLLBACK_REQUIRED"
            assert len(discovered) == 1
            assert discovered[0]["state"] == "ROLLBACK_REQUIRED"

            print(
                f"PASS ITERATION {index + 1}:",
                loaded["state"],
                "DISCOVERED",
            )

        after_hash = digest(manifest)
        after_bytes = manifest.read_bytes()

        print("HASH BEFORE:", before_hash)
        print("HASH AFTER: ", after_hash)
        print("MANIFEST BYTES UNCHANGED:", before_bytes == after_bytes)
        print("FINAL STATE:", store.load()["state"])

        assert before_hash == after_hash
        assert before_bytes == after_bytes

    print("RECOVERY READ IDEMPOTENCY TEST: PASSED")


if __name__ == "__main__":
    main()
