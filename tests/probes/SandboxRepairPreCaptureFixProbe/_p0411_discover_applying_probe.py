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
    "p0411_discover_applying_candidate",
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
    raise SystemExit("STOP: manifest not found")

before_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("MANIFEST SHA256 BEFORE:", before_hash)

found = module.JournalStore.discover(journal_root)

if not isinstance(found, list):
    raise AssertionError("discover() did not return a list")

matches = [
    item for item in found
    if item.get("transaction_id") == tx_id
]

if len(matches) != 1:
    raise AssertionError(
        f"Expected exactly one matching journal, found {len(matches)}"
    )

if matches[0].get("state") != "APPLYING":
    raise AssertionError(
        f"Expected APPLYING, got {matches[0].get('state')!r}"
    )

after_hash = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("DISCOVER RESULT COUNT:", len(found))
print("FOUND STATE:", matches[0].get("state"))
print("MANIFEST SHA256 AFTER:", after_hash)

if before_hash != after_hash:
    raise AssertionError("discover() modified the manifest")

print("DISCOVER FINDS APPLYING: PASS")
print("DISCOVER DOES NOT MODIFY MANIFEST: PASS")
print("\nDISCOVER APPLYING REGRESSION PASSED")
