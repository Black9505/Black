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
    "p03_deepcopy_failure_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class ExplodingDict(dict):
    def __deepcopy__(self, memo):
        raise RuntimeError("injected deepcopy failure")


with tempfile.TemporaryDirectory(
    prefix="p03_deepcopy_failure_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    # CREATE: failure must happen before transaction directory creation.
    create_store = module.JournalStore(root / "create_root", "create_tx")
    bad_entries = [
        ExplodingDict(path="safe.txt", before="A", after="B")
    ]

    try:
        create_store.create(bad_entries)
    except RuntimeError as exc:
        print("CREATE EXPECTED FAILURE:", type(exc).__name__, str(exc))
    else:
        raise AssertionError("CREATE unexpectedly accepted deepcopy failure")

    create_tx_dir = root / "create_root" / "create_tx"
    print("CREATE TRANSACTION DIRECTORY EXISTS:", create_tx_dir.exists())

    if create_tx_dir.exists():
        raise AssertionError("CREATE left a transaction directory")

    if (root / "create_root").exists() and list((root / "create_root").iterdir()):
        raise AssertionError("CREATE left filesystem artifacts")

    print("CREATE DEEPCOPY FAILURE CLEAN: PASS")

    # UPDATE: failed snapshot must not alter the persisted manifest.
    update_store = module.JournalStore(root / "update_root", "update_tx")
    update_store.create([
        {"path": "safe.txt", "before": "OLD", "after": "NEW"}
    ])

    manifest = update_store.manifest_path
    before_bytes = manifest.read_bytes()
    before_hash = hashlib.sha256(before_bytes).hexdigest()

    try:
        update_store.update(
            "APPLYING",
            entries=bad_entries,
        )
    except RuntimeError as exc:
        print("UPDATE EXPECTED FAILURE:", type(exc).__name__, str(exc))
    else:
        raise AssertionError("UPDATE unexpectedly accepted deepcopy failure")

    after_bytes = manifest.read_bytes()
    after_hash = hashlib.sha256(after_bytes).hexdigest()

    print("MANIFEST HASH BEFORE:", before_hash)
    print("MANIFEST HASH AFTER: ", after_hash)

    if after_bytes != before_bytes:
        raise AssertionError("UPDATE changed manifest after deepcopy failure")

    loaded = update_store.load()

    if loaded["state"] != "PREPARED":
        raise AssertionError("UPDATE changed persisted state")

    if loaded["entries"] != [
        {"path": "safe.txt", "before": "OLD", "after": "NEW"}
    ]:
        raise AssertionError("UPDATE changed persisted entries")

    print("UPDATE MANIFEST BYTE-IDENTICAL: PASS")
    print("UPDATE STATE AND ENTRIES PRESERVED: PASS")

print("P0.3 DEEPCOPY FAILURE TEST: PASS")
