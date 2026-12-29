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
    "p043_hardlink_security_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p043_hardlink_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    original = base / "disposable_original.bin"
    alias = base / "disposable_lock_alias.bin"

    original.write_bytes(b"SAFE")

    try:
        os.link(original, alias)
    except (OSError, NotImplementedError) as exc:
        print("HARDLINK CREATION UNAVAILABLE:", repr(exc))
        print("P0.4.3 RESULT: SKIPPED — hardlink creation unavailable")
        raise SystemExit(0)

    original_info = original.stat()
    alias_info = alias.stat()

    print("ORIGINAL LINK COUNT:", original_info.st_nlink)
    print("ALIAS LINK COUNT:", alias_info.st_nlink)
    print("SAME FILE ID:", (
        original_info.st_dev == alias_info.st_dev
        and original_info.st_ino == alias_info.st_ino
    ))

    try:
        module.JournalStore._reject_reparse(alias)
    except module.JournalError as exc:
        print("REPARSE CHECK REJECTED HARDLINK:", repr(str(exc)))
    else:
        print("REPARSE CHECK ACCEPTED HARDLINK: YES")

    before = original.read_bytes()

    try:
        with module._native_exclusive_transaction_lock(alias):
            print("NATIVE LOCK OPENED HARDLINK: YES")
            print("LOCK FILE SIZE WHILE LOCKED:", alias.stat().st_size)
    except Exception as exc:
        print("NATIVE LOCK REJECTED HARDLINK:", type(exc).__name__, repr(str(exc)))

    after = original.read_bytes()

    print("ORIGINAL CONTENT BEFORE:", repr(before))
    print("ORIGINAL CONTENT AFTER:", repr(after))
    print("ORIGINAL CONTENT UNCHANGED:", before == after)

    if before != after:
        raise SystemExit("FAIL: disposable original file content changed")

print("P0.4.3 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
