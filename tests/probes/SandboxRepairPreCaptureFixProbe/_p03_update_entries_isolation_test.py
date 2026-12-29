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
    "p03_update_entries_isolation",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_update_entries_",
    dir=str(candidate.parent),
) as temporary:
    store = module.JournalStore(Path(temporary), "update_isolation")

    store.create([
        {"path": "safe/original.txt", "before": "A", "after": "B"}
    ])

    entries = [
        {"path": "safe/updated.txt", "before": "OLD", "after": "NEW"}
    ]
    expected_entries = [
        {"path": "safe/updated.txt", "before": "OLD", "after": "NEW"}
    ]

    updated = store.update("APPLYING", entries=entries)

    disk_before = store.manifest_path.read_bytes()
    hash_before = hashlib.sha256(disk_before).hexdigest()

    entries[0]["path"] = "../mutated.txt"
    entries[0]["after"] = "MUTATED"
    entries.append(
        {"path": "extra.txt", "before": "X", "after": "Y"}
    )

    print("CALLER ENTRIES AFTER MUTATION:", entries)
    print("RETURNED ENTRIES AFTER MUTATION:", updated["entries"])

    if updated["entries"] != expected_entries:
        raise AssertionError("update return value aliases caller entries")

    disk_after = store.manifest_path.read_bytes()
    hash_after = hashlib.sha256(disk_after).hexdigest()
    loaded = store.load()

    print("DISK HASH BEFORE:", hash_before)
    print("DISK HASH AFTER: ", hash_after)
    print("LOADED STATE:", loaded["state"])
    print("LOADED ENTRIES:", loaded["entries"])

    if loaded["entries"] != expected_entries:
        raise AssertionError("Persisted entries changed unexpectedly")

    if loaded["state"] != "APPLYING":
        raise AssertionError("Unexpected persisted state")

    if disk_before != disk_after:
        raise AssertionError("Manifest changed after caller mutation")

    print("UPDATE INPUT ISOLATION: PASS")
    print("UPDATE RETURN VALUE ISOLATION: PASS")
    print("PERSISTED MANIFEST UNCHANGED: PASS")

print("P0.3 UPDATE ENTRIES TEST: PASS")
