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
    "p03_valid_entries_regression",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

valid_cases = [
    (
        "simple",
        [{"path": "probe.txt", "before": "OLD", "after": "NEW"}],
    ),
    (
        "nested_forward_slash",
        [{"path": "folder/subfolder/probe.txt", "before": "A", "after": "B"}],
    ),
    (
        "nested_backslash",
        [{"path": r"folder\subfolder\probe.txt", "before": "A", "after": "B"}],
    ),
    (
        "unicode",
        [{"path": "данные/тест.txt", "before": "старое", "after": "новое"}],
    ),
    (
        "empty_content",
        [{"path": "empty.txt", "before": "", "after": ""}],
    ),
    (
        "empty_list",
        [],
    ),
]

with tempfile.TemporaryDirectory(
    prefix="p03_valid_entries_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    for index, (name, entries) in enumerate(valid_cases):
        store = module.JournalStore(root / f"case_{index}", f"tx_{index}")
        created = store.create(entries)
        loaded = store.load()

        if loaded["entries"] != entries:
            raise AssertionError(f"{name}: persisted entries differ")

        if created["entries"] != entries:
            raise AssertionError(f"{name}: returned entries differ")

        print(name, "PASS")

print(f"VALID CASES: {len(valid_cases)}/{len(valid_cases)} PASS")
print("P0.3 VALID ENTRIES REGRESSION: PASS")
