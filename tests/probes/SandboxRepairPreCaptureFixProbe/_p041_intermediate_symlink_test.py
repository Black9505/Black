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
    "p041_intermediate_symlink_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p041_parent_link_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    target = base / "real_target"
    link = base / "parent_link"

    target.mkdir()

    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        print("SYMLINK CREATION UNAVAILABLE:", repr(exc))
        print("P0.4.1 RESULT: SKIPPED — environment does not permit symlink creation")
        raise SystemExit(0)

    if not link.is_symlink():
        raise SystemExit("STOP: expected parent symlink was not created")

    # The final root is below the symlink, not itself a symlink.
    journal_root = link / "journal_root"
    store = module.JournalStore(journal_root, "probe_tx")

    try:
        store.create([
            {"path": "probe.txt", "before": "OLD", "after": "NEW"}
        ])
    except module.JournalError as exc:
        print("JOURNAL REJECTED PARENT SYMLINK:", type(exc).__name__, str(exc))
        print("P0.4.1 RESULT: REJECTED")
    else:
        manifest = store.manifest_path
        print("JOURNAL ACCEPTED PARENT SYMLINK: YES")
        print("MANIFEST CREATED THROUGH LINK:", manifest.exists())
        print("RESOLVED MANIFEST PATH:", manifest.resolve())
        print("EXPECTED TARGET ROOT:", target.resolve())
        print("P0.4.1 RESULT: PARENT SYMLINK NOT BLOCKED")

print("P0.4.1 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
