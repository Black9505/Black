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
    "p02_create_mutability_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore

with tempfile.TemporaryDirectory(
    prefix="p02_create_mutability_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    entries = [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]

    store = JournalStore(root, "mutable_probe")
    created = store.create(entries)

    disk_before = store.manifest_path.read_bytes()
    disk_hash_before = hashlib.sha256(disk_before).hexdigest()

    print("CREATE COMPLETED: PASS")

    # Mutate the original caller-owned list and nested dictionary.
    entries[0]["after"] = "../changed-after-validation.txt"
    entries.append(
        {"path": "second.txt", "before": "A", "after": "B"}
    )

    print("RETURNED DOCUMENT AFTER CALLER MUTATION:", created["entries"])
    print("CALLER ENTRIES AFTER MUTATION:", entries)

    disk_after = store.manifest_path.read_bytes()
    disk_hash_after = hashlib.sha256(disk_after).hexdigest()

    loaded = store.load()

    print("DISK HASH BEFORE:", disk_hash_before)
    print("DISK HASH AFTER: ", disk_hash_after)
    print("LOADED ENTRIES:", loaded["entries"])

    if disk_before != disk_after:
        print("DISK MANIFEST CHANGED: YES")
    else:
        print("DISK MANIFEST CHANGED: NO")

    if created["entries"] == entries:
        print("RETURN VALUE ALIASES CALLER DATA: YES")
    else:
        print("RETURN VALUE ALIASES CALLER DATA: NO")

    if loaded["entries"] != [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]:
        raise AssertionError("Unexpected persisted entries")

    print("PERSISTED MANIFEST REMAINS VALID: PASS")

print("CREATE MUTABILITY PROBE: COMPLETE")
