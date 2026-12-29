import hashlib
import importlib.util
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
scan_root = Path(sys.argv[2])
junction = Path(sys.argv[3])

expected = "cc5203104e40409e105e2602eceb241b1ae4f5d8580da63313fee1fbb2821d06"
actual = hashlib.sha256(candidate.read_bytes()).hexdigest()

print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

if not junction.exists():
    raise SystemExit("STOP: Junction does not exist")

if not junction.is_dir():
    raise SystemExit("STOP: Junction target is not a directory")

spec = importlib.util.spec_from_file_location(
    "p0411_discover_child_junction_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

print("SCAN ROOT:", scan_root)
print("JUNCTION:", junction)

try:
    module.JournalStore.discover(scan_root)
except module.JournalError as exc:
    print("DISCOVER REJECTED CHILD JUNCTION: PASS")
    print("ERROR TYPE:", type(exc).__name__)
    print("ERROR:", str(exc))
else:
    raise AssertionError("discover() accepted a child Junction")

print("\nCHILD JUNCTION DISCOVERY TEST PASSED")
