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
    "p0411_create_junction_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

sandbox = candidate.parent
junction = sandbox / "_p048_junction_creation_probe" / "junction_root"
real_root = sandbox / "_p048_junction_creation_probe" / "real_root"

tx_root_name = "_p0411_create_parent_junction_probe"
tx_id = "p0411_create_junction_tx"

aliased_root = junction / tx_root_name
real_path = real_root / tx_root_name
aliased_transaction_dir = aliased_root / tx_id
real_transaction_dir = real_path / tx_id

if not junction.exists():
    raise SystemExit(f"STOP: Junction not found: {junction}")

if not real_root.exists():
    raise SystemExit(f"STOP: real target directory not found: {real_root}")

if aliased_root.exists() or real_path.exists():
    raise SystemExit("STOP: probe root already exists; refusing to reuse it")

store = module.JournalStore(aliased_root, tx_id)

try:
    result = store.create(entries=[], metadata={})
except module.JournalError as exc:
    print("CREATE THROUGH PARENT JUNCTION: PASS — rejected")
    print("ERROR:", exc)
else:
    raise AssertionError(
        f"CREATE THROUGH PARENT JUNCTION: FAIL — unexpectedly created: {result!r}"
    )

if aliased_root.exists():
    raise AssertionError("FAIL: aliased root was created")

if real_path.exists():
    raise AssertionError("FAIL: real target root was created")

if aliased_transaction_dir.exists() or real_transaction_dir.exists():
    raise AssertionError("FAIL: transaction directory was created")

print("ALIASED ROOT ABSENT: PASS")
print("REAL TARGET ROOT ABSENT: PASS")
print("TRANSACTION DIRECTORY ABSENT: PASS")
print("\nCREATE JUNCTION INTEGRATION TEST PASSED")
