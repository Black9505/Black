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
    "p0411_normal_create_load_retry01_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

sandbox = candidate.parent
journal_root = sandbox / "_p0411_normal_regression_retry01"
tx_id = "normal_create_load_retry01"

if journal_root.exists():
    raise SystemExit(f"STOP: probe root already exists: {journal_root}")

entries = [
    {
        "path": "config/probe.txt",
        "before": "OLD",
        "after": "NEW",
    }
]
metadata = {"probe": "normal_create_load_retry01"}

store = module.JournalStore(journal_root, tx_id)
created = store.create(entries=entries, metadata=metadata)

if not isinstance(created, dict):
    raise AssertionError(
        f"Unexpected create return type: {type(created).__name__}"
    )

print("NORMAL CREATE: PASS")
print("CREATE RETURN TYPE:", type(created).__name__)
print("CREATE KEYS:", sorted(created.keys()))

loaded = store.load()

if not isinstance(loaded, dict):
    raise AssertionError(
        f"Unexpected load return type: {type(loaded).__name__}"
    )

print("NORMAL LOAD: PASS")
print("LOAD RETURN TYPE:", type(loaded).__name__)
print("LOADED STATE:", loaded.get("state"))

if loaded.get("transaction_id") != tx_id:
    raise AssertionError("Transaction ID mismatch")

if loaded.get("entries") != entries:
    raise AssertionError("Entries mismatch")

if loaded.get("metadata") != metadata:
    raise AssertionError("Metadata mismatch")

if loaded.get("state") != "PREPARED":
    raise AssertionError("Unexpected initial state")

print("TRANSACTION ID: PASS")
print("ENTRIES ROUND-TRIP: PASS")
print("METADATA ROUND-TRIP: PASS")
print("INITIAL STATE: PASS")
print("\nNORMAL CREATE/LOAD REGRESSION PASSED")
