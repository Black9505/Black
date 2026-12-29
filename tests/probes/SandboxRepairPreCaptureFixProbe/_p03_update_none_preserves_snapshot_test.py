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
    "p03_update_none_preserves_snapshot",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_update_none_",
    dir=str(candidate.parent),
) as temporary:
    store = module.JournalStore(Path(temporary), "update_none")

    original_entries = [
        {"path": "safe/original.txt", "before": "OLD", "after": "NEW"}
    ]
    original_metadata = {
        "owner": "test",
        "nested": {"mode": "safe"},
        "labels": ["one", "two"],
    }

    store.create(original_entries, original_metadata)

    previously_loaded = store.load()
    expected_entries = [
        {"path": "safe/original.txt", "before": "OLD", "after": "NEW"}
    ]
    expected_metadata = {
        "owner": "test",
        "nested": {"mode": "safe"},
        "labels": ["one", "two"],
    }

    updated = store.update("APPLYING", entries=None, metadata=None)

    if updated["entries"] != expected_entries:
        raise AssertionError("update(None) did not preserve entries")

    if updated["metadata"] != expected_metadata:
        raise AssertionError("update(None) did not preserve metadata")

    # Mutate the previously loaded object after update.
    previously_loaded["entries"][0]["after"] = "MUTATED"
    previously_loaded["metadata"]["nested"]["mode"] = "MUTATED"
    previously_loaded["metadata"]["labels"].append("three")

    if updated["entries"] != expected_entries:
        raise AssertionError("Updated entries alias previously loaded object")

    if updated["metadata"] != expected_metadata:
        raise AssertionError("Updated metadata aliases previously loaded object")

    loaded_again = store.load()

    print("UPDATED STATE:", updated["state"])
    print("UPDATED ENTRIES:", updated["entries"])
    print("UPDATED METADATA:", updated["metadata"])
    print("RELOADED STATE:", loaded_again["state"])
    print("RELOADED ENTRIES:", loaded_again["entries"])
    print("RELOADED METADATA:", loaded_again["metadata"])

    if loaded_again["state"] != "APPLYING":
        raise AssertionError("Unexpected persisted state")

    if loaded_again["entries"] != expected_entries:
        raise AssertionError("Persisted entries changed unexpectedly")

    if loaded_again["metadata"] != expected_metadata:
        raise AssertionError("Persisted metadata changed unexpectedly")

    print("UPDATE NONE PRESERVES ENTRIES: PASS")
    print("UPDATE NONE PRESERVES METADATA: PASS")
    print("NO ALIAS WITH PREVIOUS LOAD RESULT: PASS")
    print("PERSISTED VALUES VERIFIED: PASS")

print("P0.3 UPDATE NONE TEST: PASS")
