import hashlib
import importlib.util
import os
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
    "p047_parent_junction_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p047_parent_junction_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    real_root = base / "real_root"
    alias_root = base / "junction_root"

    real_root.mkdir()

    print("JUNCTION CREATION:", "ATTEMPT")

    try:
        os.symlink(real_root, alias_root, target_is_directory=True)
    except OSError as exc:
        print("JUNCTION CREATION FAILED:", repr(exc))
        print("TEST STATUS: SKIPPED")
    else:
        print("JUNCTION CREATED:", alias_root.is_symlink())
        print("JUNCTION TARGET:", os.readlink(alias_root))

        transaction = alias_root / "probe_tx"
        transaction.mkdir()

        try:
            module.JournalStore._reject_reparse(transaction)
        except Exception as exc:
            print("FINAL COMPONENT CHECK REJECTED:", type(exc).__name__, str(exc))
        else:
            print("FINAL COMPONENT CHECK ACCEPTED:", True)

        try:
            module.JournalStore._reject_reparse(alias_root)
        except Exception as exc:
            print("JUNCTION COMPONENT CHECK REJECTED:", type(exc).__name__, str(exc))
        else:
            print("JUNCTION COMPONENT CHECK ACCEPTED:", True)

        print("REAL ROOT TRANSACTION EXISTS:", (real_root / "probe_tx").exists())

print("P0.4.7 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
