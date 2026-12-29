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
    "p03_create_entries_isolation",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_create_entries_",
    dir=str(candidate.parent),
) as temporary:
    store = module.JournalStore(Path(temporary), "create_isolation")

    entries = [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]

    created = store.create(entries)
    expected_entries = [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]

    disk_before = store.manifest_path.read_bytes()
    hash_before = hashlib.sha256(disk_before).hexdigest()

    entries[0]["path"] = "../mutated.txt"
    entries[0]["after"] = "MUTATED"
    entries.append(
        {"path": "extra.txt", "before": "A", "after": "B"}
    )

    print("CALLER ENTRIES AFTER MUTATION:", entries)
    print("RETURNED ENTRIES AFTER MUTATION:", created["entries"])

    if created["entries"] != expected_entries:
        raise AssertionError("create return value aliases caller entries")

    disk_after = store.manifest_path.read_bytes()
    hash_after = hashlib.sha256(disk_after).hexdigest()
    loaded = store.load()

    print("DISK HASH BEFORE:", hash_before)
    print("DISK HASH AFTER: ", hash_after)
    print("LOADED ENTRIES:", loaded["entries"])

    if loaded["entries"] != expected_entries:
        raise AssertionError("Persisted entries changed unexpectedly")

    if disk_before != disk_after:
        raise AssertionError("Manifest changed after caller mutation")

    print("CREATE INPUT ISOLATION: PASS")
    print("CREATE RETURN VALUE ISOLATION: PASS")
    print("PERSISTED MANIFEST UNCHANGED: PASS")

print("P0.3 CREATE ENTRIES TEST: PASS")
