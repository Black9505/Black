import hashlib
import importlib.util
import json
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
    "p046_external_hardlink_mutation_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p046_external_mutation_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    journal_root = base / "journals"
    external = base / "external_manifest_alias.json"

    store = module.JournalStore(journal_root, "probe_tx")
    original = store.create([
        {"path": "probe.txt", "before": "OLD", "after": "NEW"}
    ])

    manifest = store.manifest_path
    external.write_bytes(manifest.read_bytes())
    manifest.unlink()
    os.link(external, manifest)

    print("HARDLINK COUNT BEFORE MUTATION:", manifest.stat().st_nlink)
    print("SAME FILE ID BEFORE MUTATION:", (
        manifest.stat().st_dev == external.stat().st_dev
        and manifest.stat().st_ino == external.stat().st_ino
    ))

    # Change metadata through the external alias while preserving
    # the manifest schema and recomputing its unkeyed SHA-256 checksum.
    payload = {
        key: value
        for key, value in original.items()
        if key != "checksum"
    }
    payload["metadata"] = {"external_hardlink_mutation": True}
    forged = module.JournalStore._seal(payload)
    forged_bytes = module.JournalStore._canonical(forged)

    external.write_bytes(forged_bytes)

    print("EXTERNAL ALIAS WRITE COMPLETE:", True)
    print("MANIFEST BYTES MATCH EXTERNAL:", manifest.read_bytes() == external.read_bytes())

    try:
        loaded = store.load()
    except module.JournalError as exc:
        print("LOAD REJECTED MUTATED MANIFEST:", type(exc).__name__, str(exc))
        load_accepted = False
    else:
        load_accepted = True
        print("LOAD ACCEPTED MUTATED MANIFEST: YES")
        print("LOADED STATE:", loaded["state"])
        print("LOADED METADATA:", json.dumps(
            loaded["metadata"],
            ensure_ascii=False,
            sort_keys=True,
        ))

    try:
        discovered = module.JournalStore.discover(journal_root)
    except module.JournalError as exc:
        print("DISCOVER REJECTED MUTATED MANIFEST:", type(exc).__name__, str(exc))
        discover_accepted = False
    else:
        discover_accepted = True
        print("DISCOVER ACCEPTED MUTATED MANIFEST: YES")
        print("DISCOVERED COUNT:", len(discovered))
        if discovered:
            print("DISCOVERED STATE:", discovered[0]["state"])
            print("DISCOVERED METADATA:", json.dumps(
                discovered[0]["metadata"],
                ensure_ascii=False,
                sort_keys=True,
            ))

    print("LOAD ACCEPTED:", load_accepted)
    print("DISCOVER ACCEPTED:", discover_accepted)

print("P0.4.6 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
