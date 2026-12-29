import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p03_create_metadata_isolation",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_create_metadata_",
    dir=str(candidate.parent),
) as temporary:
    store = module.JournalStore(Path(temporary), "metadata_isolation")

    metadata = {
        "owner": "test",
        "options": {"mode": "safe"},
        "labels": ["one", "two"],
    }

    expected_metadata = {
        "owner": "test",
        "options": {"mode": "safe"},
        "labels": ["one", "two"],
    }

    created = store.create(
        [{"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}],
        metadata,
    )

    disk_before = store.manifest_path.read_bytes()
    hash_before = hashlib.sha256(disk_before).hexdigest()

    metadata["options"]["mode"] = "mutated"
    metadata["labels"].append("three")
    metadata["owner"] = "changed"

    print("CALLER METADATA AFTER MUTATION:", metadata)
    print("RETURNED METADATA AFTER MUTATION:", created["metadata"])

    if created["metadata"] != expected_metadata:
        raise AssertionError("create return value aliases caller metadata")

    disk_after = store.manifest_path.read_bytes()
    hash_after = hashlib.sha256(disk_after).hexdigest()
    loaded = store.load()

    print("DISK HASH BEFORE:", hash_before)
    print("DISK HASH AFTER: ", hash_after)
    print("LOADED METADATA:", loaded["metadata"])

    if loaded["metadata"] != expected_metadata:
        raise AssertionError("Persisted metadata changed unexpectedly")

    if disk_before != disk_after:
        raise AssertionError("Manifest changed after metadata mutation")

    print("CREATE METADATA INPUT ISOLATION: PASS")
    print("CREATE METADATA RETURN ISOLATION: PASS")
    print("PERSISTED METADATA UNCHANGED: PASS")

print("P0.3 CREATE METADATA TEST: PASS")
