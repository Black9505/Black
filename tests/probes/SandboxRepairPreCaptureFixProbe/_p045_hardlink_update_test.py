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
    "p045_hardlink_update_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p045_hardlink_update_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    journal_root = base / "journals"
    external = base / "external_manifest_copy.json"

    store = module.JournalStore(journal_root, "probe_tx")
    store.create([
        {"path": "probe.txt", "before": "OLD", "after": "NEW"}
    ])

    manifest = store.manifest_path
    external.write_bytes(manifest.read_bytes())
    manifest.unlink()
    os.link(external, manifest)

    before_manifest_id = (
        manifest.stat().st_dev,
        manifest.stat().st_ino,
    )
    before_external_id = (
        external.stat().st_dev,
        external.stat().st_ino,
    )

    print("BEFORE UPDATE LINK COUNT:", manifest.stat().st_nlink)
    print("BEFORE UPDATE SAME FILE ID:", before_manifest_id == before_external_id)

    updated = store.update("APPLYING")

    after_manifest_id = (
        manifest.stat().st_dev,
        manifest.stat().st_ino,
    )
    after_external_id = (
        external.stat().st_dev,
        external.stat().st_ino,
    )

    print("UPDATE RETURNED STATE:", updated["state"])
    print("RELOADED STATE:", store.load()["state"])
    print("AFTER UPDATE MANIFEST LINK COUNT:", manifest.stat().st_nlink)
    print("AFTER UPDATE EXTERNAL LINK COUNT:", external.stat().st_nlink)
    print("AFTER UPDATE SAME FILE ID:", after_manifest_id == after_external_id)
    print("MANIFEST FILE ID CHANGED:", before_manifest_id != after_manifest_id)
    print("EXTERNAL FILE ID UNCHANGED:", before_external_id == after_external_id)

    external_document = module.json.loads(external.read_text(encoding="utf-8"))
    print("EXTERNAL ALIAS STATE:", external_document["state"])

print("P0.4.5 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
