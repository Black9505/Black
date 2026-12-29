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
    "p03_create_invalid_entries_before_directory",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p03_create_invalid_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)
    store = module.JournalStore(root, "invalid_create")

    try:
        store.create([
            {"path": "../escape.txt", "before": "A", "after": "B"}
        ])
    except module.JournalError as exc:
        print("EXPECTED JOURNAL ERROR:", type(exc).__name__, str(exc))
    else:
        raise AssertionError("Invalid entries were accepted")

    transaction_dir = root / "invalid_create"

    print("ROOT EXISTS:", root.exists())
    print("TRANSACTION DIRECTORY EXISTS:", transaction_dir.exists())

    if transaction_dir.exists():
        raise AssertionError(
            "Transaction directory was created before validation completed"
        )

    remaining = list(root.iterdir())
    print("ROOT CONTENTS:", [item.name for item in remaining])

    if remaining:
        raise AssertionError("Unexpected filesystem artifacts remain")

    print("INVALID CREATE REJECTED: PASS")
    print("NO TRANSACTION DIRECTORY CREATED: PASS")
    print("NO FILESYSTEM ARTIFACTS: PASS")

print("P0.3 CREATE VALIDATION ORDER TEST: PASS")
