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
    "p0411_normal_discover_candidate",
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

before = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("MANIFEST SHA256 BEFORE DISCOVER:", before)

found = module.JournalStore.discover(journal_root)

if not isinstance(found, list):
    raise AssertionError(
        f"Unexpected discover return type: {type(found).__name__}"
    )

print("NORMAL DISCOVER: PASS")
print("DISCOVER RETURN TYPE:", type(found).__name__)
print("DISCOVER COUNT:", len(found))

matches = [
    item for item in found
    if isinstance(item, dict) and item.get("transaction_id") == tx_id
]

if len(matches) != 1:
    raise AssertionError(
        f"Expected exactly one matching journal, got {len(matches)}"
    )

if matches[0].get("state") != "PREPARED":
    raise AssertionError("Discovered journal has unexpected state")

after = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("MANIFEST SHA256 AFTER DISCOVER:", after)

if before != after:
    raise AssertionError("Manifest changed during discover")

print("TRANSACTION DISCOVERED: PASS")
print("DISCOVERED STATE: PREPARED")
print("MANIFEST UNCHANGED: PASS")
print("\nNORMAL DISCOVER REGRESSION PASSED")
