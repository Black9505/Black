import hashlib
import importlib.util
import sys
from pathlib import Path

candidate = Path(sys.argv[1])
alias = Path(sys.argv[2])
real = Path(sys.argv[3])

expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p049_parent_junction_bypass_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

print("JUNCTION PATH:", alias)
print("REAL TARGET:", real)

try:
    module.JournalStore._reject_reparse(alias)
except Exception as exc:
    print("DIRECT JUNCTION CHECK:", "REJECTED", type(exc).__name__, str(exc))
else:
    print("DIRECT JUNCTION CHECK:", "ACCEPTED")

nested_root = alias / "nested_journals"
store = module.JournalStore(nested_root, "probe_tx")

try:
    created = store.create([
        {"path": "probe.txt", "before": "OLD", "after": "NEW"}
    ])
except Exception as exc:
    print("CREATE THROUGH PARENT JUNCTION:", "REJECTED", type(exc).__name__, str(exc))
else:
    print("CREATE THROUGH PARENT JUNCTION:", "ACCEPTED")
    print("CREATED STATE:", created["state"])
    print("STORE ROOT:", store.root)
    print("TRANSACTION DIRECTORY EXISTS THROUGH ALIAS:",
          (nested_root / "probe_tx").is_dir())
    print("TRANSACTION DIRECTORY EXISTS IN REAL TARGET:",
          (real / "nested_journals" / "probe_tx").is_dir())

    for label, path in [
        ("NESTED ROOT FINAL COMPONENT", nested_root),
        ("TRANSACTION FINAL COMPONENT", nested_root / "probe_tx"),
    ]:
        try:
            module.JournalStore._reject_reparse(path)
        except Exception as exc:
            print(label + ":", "REJECTED", type(exc).__name__, str(exc))
        else:
            print(label + ":", "ACCEPTED")

print("P0.4.9 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
