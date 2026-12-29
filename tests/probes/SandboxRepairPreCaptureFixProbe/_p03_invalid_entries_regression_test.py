import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p03_invalid_entries_regression",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

valid_entry = {"path": "safe.txt", "before": "A", "after": "B"}

cases = [
    ("empty_path", [{"path": "", "before": "A", "after": "B"}]),
    ("absolute_drive", [{"path": "C:/Windows/test.txt", "before": "A", "after": "B"}]),
    ("rooted_slash", [{"path": "/root/test.txt", "before": "A", "after": "B"}]),
    ("unc", [{"path": r"\\server\share\test.txt", "before": "A", "after": "B"}]),
    ("parent_traversal", [{"path": "../escape.txt", "before": "A", "after": "B"}]),
    ("nested_traversal", [{"path": "safe/../../escape.txt", "before": "A", "after": "B"}]),
    ("dot_component", [{"path": "safe/./test.txt", "before": "A", "after": "B"}]),
    ("empty_component", [{"path": "safe//test.txt", "before": "A", "after": "B"}]),
    ("ads", [{"path": "file.txt:stream", "before": "A", "after": "B"}]),
    ("reserved_con", [{"path": "CON", "before": "A", "after": "B"}]),
    ("reserved_nul_extension", [{"path": "NUL.txt", "before": "A", "after": "B"}]),
    ("reserved_com1", [{"path": "COM1.log", "before": "A", "after": "B"}]),
    ("trailing_dot", [{"path": "file.", "before": "A", "after": "B"}]),
    ("trailing_space", [{"path": "file ", "before": "A", "after": "B"}]),
    ("wildcard", [{"path": "file*.txt", "before": "A", "after": "B"}]),
    ("question_mark", [{"path": "file?.txt", "before": "A", "after": "B"}]),
    ("control_char", [{"path": "bad\x01name.txt", "before": "A", "after": "B"}]),
    ("before_not_string", [{"path": "safe.txt", "before": 1, "after": "B"}]),
    ("after_not_string", [{"path": "safe.txt", "before": "A", "after": None}]),
    ("path_not_string", [{"path": 123, "before": "A", "after": "B"}]),
    ("missing_field", [{"path": "safe.txt", "before": "A"}]),
    ("extra_field", [{"path": "safe.txt", "before": "A", "after": "B", "extra": 1}]),
    ("non_object_entry", ["safe.txt"]),
    ("non_list_entries", {"path": "safe.txt"}),
    ("case_duplicate", [
        {"path": "Folder/File.txt", "before": "A", "after": "B"},
        {"path": "folder/file.TXT", "before": "C", "after": "D"},
    ]),
    ("separator_duplicate", [
        {"path": "folder/sub/file.txt", "before": "A", "after": "B"},
        {"path": r"folder\sub\file.txt", "before": "C", "after": "D"},
    ]),
]

passed = 0

with tempfile.TemporaryDirectory(
    prefix="p03_invalid_entries_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    for index, (name, entries) in enumerate(cases):
        store = module.JournalStore(root / f"case_{index}", f"tx_{index}")

        try:
            store.create(entries)
        except module.JournalError:
            print(name, "PASS")
            passed += 1
        else:
            raise AssertionError(f"{name}: invalid entries were accepted")

print(f"INVALID CASES: {passed}/{len(cases)} PASS")

if passed != len(cases):
    raise AssertionError("One or more invalid cases were accepted")

print("P0.3 INVALID ENTRIES REGRESSION: PASS")
