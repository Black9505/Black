import hashlib
import importlib.util
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "cc5203104e40409e105e2602eceb241b1ae4f5d8580da63313fee1fbb2821d06"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p0411_normal_update_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

sandbox = candidate.parent
journal_root = sandbox / "_p0411_normal_regression_retry01"
tx_id = "normal_create_load_retry01"

manifest = journal_root / tx_id / "manifest.json"

if not manifest.is_file():
    raise SystemExit(f"STOP: expected manifest not found: {manifest}")

store = module.JournalStore(journal_root, tx_id)

before = store.load()
if before.get("state") != "PREPARED":
    raise SystemExit(
        f"STOP: expected PREPARED before update, got {before.get('state')!r}"
    )

before_entries = before.get("entries")
before_metadata = before.get("metadata")

print("STATE BEFORE UPDATE:", before.get("state"))

updated = store.update("APPLYING")

if not isinstance(updated, dict):
    raise AssertionError(
        f"Unexpected update return type: {type(updated).__name__}"
    )

print("UPDATE RETURN TYPE:", type(updated).__name__)
print("UPDATE RETURN STATE:", updated.get("state"))

loaded = store.load()

if loaded.get("state") != "APPLYING":
    raise AssertionError("State did not persist as APPLYING")

if loaded.get("transaction_id") != tx_id:
    raise AssertionError("Transaction ID changed")

if loaded.get("entries") != before_entries:
    raise AssertionError("Entries changed unexpectedly")

if loaded.get("metadata") != before_metadata:
    raise AssertionError("Metadata changed unexpectedly")

print("UPDATE PREPARED -> APPLYING: PASS")
print("STATE PERSISTENCE: PASS")
print("TRANSACTION ID PRESERVED: PASS")
print("ENTRIES PRESERVED: PASS")
print("METADATA PRESERVED: PASS")

digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("UPDATED MANIFEST SHA256:", digest)

print("\nNORMAL UPDATE REGRESSION PASSED")
