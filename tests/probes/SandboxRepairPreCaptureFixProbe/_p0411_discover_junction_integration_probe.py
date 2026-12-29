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
    "p0411_discover_junction_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

sandbox = candidate.parent
probe_base = sandbox / "_p048_junction_creation_probe"
junction = probe_base / "junction_root"
real_root = probe_base / "real_root"

root_name = "_p0411_load_parent_junction_probe"
tx_id = "p0411_load_junction_tx"

real_journal_root = real_root / root_name
aliased_journal_root = junction / root_name
manifest = real_journal_root / tx_id / "manifest.json"

if not junction.exists():
    raise SystemExit(f"STOP: Junction not found: {junction}")

if not manifest.is_file():
    raise SystemExit(f"STOP: expected existing manifest not found: {manifest}")

before = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("EXISTING MANIFEST: FOUND")
print("MANIFEST SHA256 BEFORE DISCOVER:", before)

try:
    module.JournalStore.discover(aliased_journal_root)
except module.JournalError as exc:
    print("DISCOVER THROUGH PARENT JUNCTION: PASS — rejected")
    print("ERROR:", exc)
else:
    raise AssertionError(
        "DISCOVER THROUGH PARENT JUNCTION: FAIL — path was accepted"
    )

if not manifest.is_file():
    raise AssertionError("FAIL: original manifest disappeared")

after = hashlib.sha256(manifest.read_bytes()).hexdigest()
print("MANIFEST SHA256 AFTER DISCOVER:", after)

if before != after:
    raise AssertionError("FAIL: manifest bytes changed during rejected discover")

print("ORIGINAL MANIFEST PRESERVED: PASS")
print("\nDISCOVER JUNCTION INTEGRATION TEST PASSED")
