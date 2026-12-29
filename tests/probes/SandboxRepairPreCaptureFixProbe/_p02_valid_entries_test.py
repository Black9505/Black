import hashlib
import importlib.util
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p02_hardening_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

validator = module.JournalStore._validate_entries

valid_cases = [
    [{"path": "probe.txt", "before": "OLD", "after": "NEW"}],
    [{"path": "folder/probe.txt", "before": "OLD", "after": "NEW"}],
    [{"path": r"folder\nested\probe.txt", "before": "OLD", "after": "NEW"}],
    [{"path": "данные/тест.txt", "before": "до", "after": "после"}],
    [{"path": "empty.txt", "before": "", "after": ""}],
    [],
]

for index, entries in enumerate(valid_cases, 1):
    result = validator(entries)
    if result is not entries:
        raise AssertionError(f"Case {index}: validator changed the list object")
    if result != entries:
        raise AssertionError(f"Case {index}: validator changed entry data")
    print(f"VALID CASE {index}: PASS")

print("VALID CASES:", len(valid_cases))
print("P0.2 VALID ENTRIES TEST: PASS")
