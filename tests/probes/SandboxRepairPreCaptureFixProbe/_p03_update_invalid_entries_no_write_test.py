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
    "p03_update_invalid_entries_no_write",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_update_invalid_",
    dir=str(candidate.parent),
) as temporary:
    store = module.JournalStore(Path(temporary), "invalid_update")

    store.create(
        [{"path": "safe/original.txt", "before": "OLD", "after": "NEW"}],
        {"owner": "original"},
    )

    before = store.manifest_path.read_bytes()
    before_hash = hashlib.sha256(before).hexdigest()

    invalid_entries = [
        {"path": "../escape.txt", "before": "A", "after": "B"}
    ]

    try:
        store.update("APPLYING", entries=invalid_entries)
    except module.JournalError as exc:
        print("EXPECTED JOURNAL ERROR:", type(exc).__name__, str(exc))
    else:
        raise AssertionError("Invalid entries were accepted")

    after = store.manifest_path.read_bytes()
    after_hash = hashlib.sha256(after).hexdigest()
    loaded = store.load()

    print("MANIFEST HASH BEFORE:", before_hash)
    print("MANIFEST HASH AFTER: ", after_hash)
    print("RELOADED STATE:", loaded["state"])
    print("RELOADED ENTRIES:", loaded["entries"])
    print("RELOADED METADATA:", loaded["metadata"])

    if before != after:
        raise AssertionError("Manifest changed after rejected update")

    if loaded["state"] != "PREPARED":
        raise AssertionError("State changed after rejected update")

    if loaded["entries"] != [
        {"path": "safe/original.txt", "before": "OLD", "after": "NEW"}
    ]:
        raise AssertionError("Entries changed after rejected update")

    if loaded["metadata"] != {"owner": "original"}:
        raise AssertionError("Metadata changed after rejected update")

    print("INVALID ENTRIES REJECTED: PASS")
    print("MANIFEST BYTE-FOR-BYTE UNCHANGED: PASS")
    print("STATE AND DATA PRESERVED: PASS")

print("P0.3 UPDATE INVALID ENTRIES TEST: PASS")
