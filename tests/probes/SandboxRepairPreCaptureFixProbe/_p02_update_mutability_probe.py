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
    "p02_update_mutability_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore

with tempfile.TemporaryDirectory(
    prefix="p02_update_mutability_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    store = JournalStore(root, "update_mutable_probe")
    store.create([
        {"path": "initial.txt", "before": "OLD", "after": "NEW"}
    ])

    new_entries = [
        {"path": "safe/updated.txt", "before": "BEFORE", "after": "AFTER"}
    ]

    updated = store.update("APPLYING", entries=new_entries)

    disk_before = store.manifest_path.read_bytes()
    hash_before = hashlib.sha256(disk_before).hexdigest()

    print("UPDATE COMPLETED: PASS")

    new_entries[0]["path"] = "../mutated-after-validation.txt"
    new_entries.append(
        {"path": "extra.txt", "before": "A", "after": "B"}
    )

    print("RETURNED DOCUMENT AFTER MUTATION:", updated["entries"])
    print("CALLER ENTRIES AFTER MUTATION:", new_entries)

    disk_after = store.manifest_path.read_bytes()
    hash_after = hashlib.sha256(disk_after).hexdigest()

    loaded = store.load()

    print("DISK HASH BEFORE:", hash_before)
    print("DISK HASH AFTER: ", hash_after)
    print("LOADED ENTRIES:", loaded["entries"])

    print(
        "RETURN VALUE ALIASES CALLER DATA:",
        updated["entries"] == new_entries,
    )
    print("DISK MANIFEST CHANGED:", disk_before != disk_after)

    if loaded["state"] != "APPLYING":
        raise AssertionError("Unexpected persisted state")

    if loaded["entries"] != [
        {"path": "safe/updated.txt", "before": "BEFORE", "after": "AFTER"}
    ]:
        raise AssertionError("Persisted entries unexpectedly changed")

    print("PERSISTED UPDATE REMAINS VALID: PASS")

print("UPDATE MUTABILITY PROBE: COMPLETE")
