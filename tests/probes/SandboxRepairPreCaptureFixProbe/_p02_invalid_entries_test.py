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
    "p02_invalid_entries_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

validator = module.JournalStore._validate_entries

invalid_cases = [
    ("empty path", [{"path": "", "before": "A", "after": "B"}]),
    ("absolute drive path", [{"path": "C:/Windows/test.txt", "before": "A", "after": "B"}]),
    ("rooted slash path", [{"path": "/Windows/test.txt", "before": "A", "after": "B"}]),
    ("UNC path", [{"path": r"\\server\share\test.txt", "before": "A", "after": "B"}]),
    ("parent traversal", [{"path": "../outside.txt", "before": "A", "after": "B"}]),
    ("nested parent traversal", [{"path": "folder/../../outside.txt", "before": "A", "after": "B"}]),
    ("dot component", [{"path": "folder/./test.txt", "before": "A", "after": "B"}]),
    ("empty component", [{"path": "folder//test.txt", "before": "A", "after": "B"}]),
    ("alternate stream", [{"path": "test.txt:stream", "before": "A", "after": "B"}]),
    ("reserved CON", [{"path": "CON", "before": "A", "after": "B"}]),
    ("reserved NUL with extension", [{"path": "NUL.txt", "before": "A", "after": "B"}]),
    ("reserved COM1", [{"path": "folder/COM1.log", "before": "A", "after": "B"}]),
    ("trailing dot", [{"path": "test.txt.", "before": "A", "after": "B"}]),
    ("trailing space", [{"path": "test.txt ", "before": "A", "after": "B"}]),
    ("wildcard", [{"path": "test*.txt", "before": "A", "after": "B"}]),
    ("question mark", [{"path": "test?.txt", "before": "A", "after": "B"}]),
    ("control character", [{"path": "bad\x01name.txt", "before": "A", "after": "B"}]),
    ("non-string before", [{"path": "test.txt", "before": 1, "after": "B"}]),
    ("non-string after", [{"path": "test.txt", "before": "A", "after": None}]),
    ("non-string path", [{"path": 123, "before": "A", "after": "B"}]),
    ("missing key", [{"path": "test.txt", "before": "A"}]),
    ("extra key", [{"path": "test.txt", "before": "A", "after": "B", "extra": 1}]),
    ("non-object entry", ["not-an-object"]),
    ("non-list entries", {"path": "test.txt", "before": "A", "after": "B"}),
    (
        "case-insensitive duplicate",
        [
            {"path": "Folder/Test.txt", "before": "A", "after": "B"},
            {"path": "folder/test.TXT", "before": "B", "after": "C"},
        ],
    ),
    (
        "separator-normalized duplicate",
        [
            {"path": r"folder\test.txt", "before": "A", "after": "B"},
            {"path": "folder/test.txt", "before": "B", "after": "C"},
        ],
    ),
]

failures = []

for name, entries in invalid_cases:
    try:
        validator(entries)
    except module.JournalError:
        print(f"REJECTED: {name}: PASS")
    except Exception as exc:
        failures.append((name, f"unexpected exception: {type(exc).__name__}: {exc}"))
        print(f"UNEXPECTED: {name}: FAIL")
    else:
        failures.append((name, "invalid input was accepted"))
        print(f"ACCEPTED INVALID: {name}: FAIL")

print("INVALID CASES:", len(invalid_cases))
print("FAILURES:", len(failures))

if failures:
    for name, reason in failures:
        print("FAILURE DETAIL:", name, "-", reason)
    raise SystemExit(1)

print("P0.2 INVALID ENTRIES TEST: PASS")
