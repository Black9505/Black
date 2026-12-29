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
    "p0411_runtime_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

check = module._reject_reparse_chain
JournalError = module.JournalError

sandbox = candidate.parent
junction = sandbox / "_p048_junction_creation_probe" / "junction_root"
junction_child = junction / "nested_journals"
missing_tail = sandbox / "_p0411_missing_parent" / "child" / "leaf"

def expect_accept(label, path):
    try:
        check(path)
    except Exception as exc:
        print(f"{label}: FAIL — unexpected {type(exc).__name__}: {exc}")
        raise
    print(f"{label}: PASS — accepted")

def expect_reject(label, path):
    try:
        check(path)
    except JournalError as exc:
        print(f"{label}: PASS — rejected: {exc}")
        return
    raise AssertionError(f"{label}: expected JournalError, but path was accepted")

if not junction.exists():
    raise SystemExit(f"STOP: expected existing Junction not found: {junction}")

expect_accept("ORDINARY SANDBOX PATH", sandbox)
expect_reject("JUNCTION ITSELF", junction)
expect_reject("PATH THROUGH JUNCTION", junction_child)
expect_accept("MISSING TAIL UNDER ORDINARY DIRECTORY", missing_tail)

print("\nALL FOUR RUNTIME CASES PASSED")
