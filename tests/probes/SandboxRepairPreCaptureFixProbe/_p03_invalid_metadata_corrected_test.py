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
    "p03_invalid_metadata_corrected",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

entries = [{"path": "safe.txt", "before": "OLD", "after": "NEW"}]
invalid_metadata = [
    ("list", []),
    ("string", "metadata"),
    ("integer", 123),
]

with tempfile.TemporaryDirectory(
    prefix="p03_metadata_corrected_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    # CREATE: reject invalid non-None metadata before directory creation.
    for index, (name, value) in enumerate(invalid_metadata):
        store = module.JournalStore(root / f"invalid_create_{index}", "tx")

        try:
            store.create(entries, metadata=value)
        except module.JournalError as exc:
            print("CREATE", name, "REJECTED: PASS", str(exc))
        else:
            raise AssertionError(f"CREATE accepted invalid metadata: {name}")

        tx_dir = root / f"invalid_create_{index}" / "tx"
        if tx_dir.exists():
            raise AssertionError(f"CREATE left transaction directory: {name}")

    print("CREATE INVALID METADATA: 3/3 PASS")

    # CREATE: None means default empty metadata.
    none_create = module.JournalStore(root / "none_create", "tx")
    created = none_create.create(entries, metadata=None)
    loaded = none_create.load()

    if created["metadata"] != {} or loaded["metadata"] != {}:
        raise AssertionError("CREATE metadata=None did not produce {}")

    print("CREATE METADATA NONE DEFAULTS TO EMPTY OBJECT: PASS")

    # UPDATE: reject invalid non-None metadata without changing manifest.
    store = module.JournalStore(root / "update_root", "update_tx")
    store.create(entries, metadata={"source": "baseline"})

    manifest = store.manifest_path
    before = manifest.read_bytes()
    before_hash = hashlib.sha256(before).hexdigest()

    for name, value in invalid_metadata:
        try:
            store.update("APPLYING", metadata=value)
        except module.JournalError as exc:
            print("UPDATE", name, "REJECTED: PASS", str(exc))
        else:
            raise AssertionError(f"UPDATE accepted invalid metadata: {name}")

        if manifest.read_bytes() != before:
            raise AssertionError(f"UPDATE changed manifest: {name}")

    after_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
    print("UPDATE HASH BEFORE:", before_hash)
    print("UPDATE HASH AFTER: ", after_hash)

    if before_hash != after_hash:
        raise AssertionError("Manifest hash changed")

    # UPDATE: None means preserve existing metadata.
    updated = store.update("APPLYING", metadata=None)
    loaded = store.load()

    expected_metadata = {"source": "baseline"}
    if updated["metadata"] != expected_metadata:
        raise AssertionError("UPDATE return metadata was not preserved")
    if loaded["metadata"] != expected_metadata:
        raise AssertionError("UPDATE persisted metadata was not preserved")
    if loaded["state"] != "APPLYING":
        raise AssertionError("UPDATE state did not advance")

    print("UPDATE METADATA NONE PRESERVES EXISTING OBJECT: PASS")
    print("UPDATE INVALID METADATA: 3/3 PASS")
    print("UPDATE MANIFEST PRESERVED ON REJECTION: PASS")

print("P0.3 CORRECTED METADATA TEST: PASS")
