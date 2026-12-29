import hashlib
import importlib.util
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
alias = Path(sys.argv[2])

expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"
actual = hashlib.sha256(candidate.read_bytes()).hexdigest()

print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p0410_junction_load_discover_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

journal_root = alias / "nested_journals"
store = module.JournalStore(journal_root, "probe_tx")

print("JOURNAL ROOT:", journal_root)
print("MANIFEST EXISTS:", store.manifest_path.is_file())

try:
    loaded = store.load()
except Exception as exc:
    print("LOAD THROUGH PARENT JUNCTION:", "REJECTED", type(exc).__name__, str(exc))
else:
    print("LOAD THROUGH PARENT JUNCTION:", "ACCEPTED")
    print("LOADED STATE:", loaded["state"])
    print("LOADED TRANSACTION ID:", loaded["transaction_id"])

try:
    discovered = module.JournalStore.discover(journal_root)
except Exception as exc:
    print("DISCOVER THROUGH PARENT JUNCTION:", "REJECTED", type(exc).__name__, str(exc))
else:
    print("DISCOVER THROUGH PARENT JUNCTION:", "ACCEPTED")
    print("DISCOVERED COUNT:", len(discovered))
    print("DISCOVERED STATES:", [item["state"] for item in discovered])

print("P0.4.10 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
