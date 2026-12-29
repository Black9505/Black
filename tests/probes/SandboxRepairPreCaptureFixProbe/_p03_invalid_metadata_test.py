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
    "p03_invalid_metadata_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

valid_entries = [
    {"path": "safe.txt", "before": "OLD", "after": "NEW"}
]

invalid_metadata = [
    ("list", []),
    ("string", "metadata"),
    ("integer", 123),
    ("null", None),
]

with tempfile.TemporaryDirectory(
    prefix="p03_invalid_metadata_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    for index, (name, value) in enumerate(invalid_metadata):
        store = module.JournalStore(root / f"create_{index}", "tx")

        try:
            store.create(valid_entries, metadata=value)
        except module.JournalError as exc:
            print("CREATE", name, "PASS:", str(exc))
        else:
            raise AssertionError(f"CREATE accepted invalid metadata: {name}")

        transaction_dir = root / f"create_{index}" / "tx"
        if transaction_dir.exists():
            raise AssertionError(
                f"CREATE created transaction directory for {name}"
            )

    print("CREATE INVALID METADATA: 4/4 PASS")

    update_store = module.JournalStore(root / "update_root", "update_tx")
    update_store.create(valid_entries, metadata={"source": "baseline"})

    manifest = update_store.manifest_path
    before = manifest.read_bytes()
    before_hash = hashlib.sha256(before).hexdigest()

    for name, value in invalid_metadata:
        try:
            update_store.update("APPLYING", metadata=value)
        except module.JournalError as exc:
            print("UPDATE", name, "PASS:", str(exc))
        else:
            raise AssertionError(f"UPDATE accepted invalid metadata: {name}")

        if manifest.read_bytes() != before:
            raise AssertionError(
                f"UPDATE changed manifest after invalid metadata: {name}"
            )

    after = manifest.read_bytes()
    after_hash = hashlib.sha256(after).hexdigest()

    print("UPDATE HASH BEFORE:", before_hash)
    print("UPDATE HASH AFTER: ", after_hash)

    loaded = update_store.load()
    if loaded["state"] != "PREPARED":
        raise AssertionError("UPDATE changed state")

    if loaded["metadata"] != {"source": "baseline"}:
        raise AssertionError("UPDATE changed metadata")

    print("UPDATE INVALID METADATA: 4/4 PASS")
    print("UPDATE MANIFEST PRESERVED: PASS")

print("P0.3 INVALID METADATA TEST: PASS")
