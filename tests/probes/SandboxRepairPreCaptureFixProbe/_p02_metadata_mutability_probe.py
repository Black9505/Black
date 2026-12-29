import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p02_metadata_mutability_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore

with tempfile.TemporaryDirectory(
    prefix="p02_metadata_mutability_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    entries = [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]
    metadata = {
        "owner": "test",
        "options": {"mode": "safe"},
        "labels": ["one", "two"],
    }

    store = JournalStore(root, "metadata_probe")
    created = store.create(entries, metadata)

    disk_before = store.manifest_path.read_bytes()
    hash_before = hashlib.sha256(disk_before).hexdigest()

    metadata["options"]["mode"] = "changed"
    metadata["labels"].append("three")

    print("RETURNED METADATA AFTER INPUT MUTATION:", created["metadata"])

    disk_after = store.manifest_path.read_bytes()
    hash_after = hashlib.sha256(disk_after).hexdigest()

    loaded = store.load()

    print("DISK HASH BEFORE:", hash_before)
    print("DISK HASH AFTER: ", hash_after)
    print("LOADED METADATA:", loaded["metadata"])
    print(
        "RETURN VALUE ALIASES NESTED METADATA:",
        created["metadata"]["options"]["mode"] == "changed",
    )

    if loaded["metadata"] != {
        "owner": "test",
        "options": {"mode": "safe"},
        "labels": ["one", "two"],
    }:
        raise AssertionError("Persisted metadata unexpectedly changed")

    print("PERSISTED METADATA REMAINS VALID: PASS")

print("METADATA MUTABILITY PROBE: COMPLETE")
