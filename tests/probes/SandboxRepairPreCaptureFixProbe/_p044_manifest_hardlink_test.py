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
    "p044_manifest_hardlink_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p044_manifest_link_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    journal_root = base / "journals"
    external = base / "external_manifest_copy.json"

    store = module.JournalStore(journal_root, "probe_tx")
    created = store.create([
        {"path": "probe.txt", "before": "OLD", "after": "NEW"}
    ])

    manifest = store.manifest_path
    original_bytes = manifest.read_bytes()

    external.write_bytes(original_bytes)
    manifest.unlink()

    try:
        os.link(external, manifest)
    except (OSError, NotImplementedError) as exc:
        print("MANIFEST HARDLINK CREATION UNAVAILABLE:", repr(exc))
        print("P0.4.4 RESULT: SKIPPED")
        raise SystemExit(0)

    print("MANIFEST LINK COUNT:", manifest.stat().st_nlink)
    print(
        "SAME FILE ID:",
        manifest.stat().st_dev == external.stat().st_dev
        and manifest.stat().st_ino == external.stat().st_ino,
    )

    try:
        loaded = store.load()
    except module.JournalError as exc:
        print("LOAD REJECTED HARDLINK MANIFEST:", type(exc).__name__, str(exc))
        print("P0.4.4 RESULT: REJECTED")
    else:
        print("LOAD ACCEPTED HARDLINK MANIFEST: YES")
        print("LOADED STATE:", loaded["state"])
        print("LOADED TRANSACTION ID:", loaded["transaction_id"])
        print("LOADED CONTENT MATCHES ORIGINAL:", loaded == created)
        print("P0.4.4 RESULT: HARDLINK MANIFEST ACCEPTED")

print("P0.4.4 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
