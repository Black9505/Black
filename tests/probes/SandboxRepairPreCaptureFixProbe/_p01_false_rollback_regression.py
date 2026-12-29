import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(candidate.parent))

spec = importlib.util.spec_from_file_location(
    "durable_journal_v23_p01_test",
    candidate,
)
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load candidate module")

module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore
JournalError = module.JournalError

print("CANDIDATE:", candidate)
print("CANDIDATE SHA256:", hashlib.sha256(candidate.read_bytes()).hexdigest())

with tempfile.TemporaryDirectory(prefix="p01_false_rollback_") as temp:
    root = Path(temp)
    probe = root / "probe.txt"
    probe.write_text("NEW", encoding="utf-8")

    store = JournalStore(root / "journals", "p01_regression")

    store.create(
        entries=[
            {
                "path": str(probe),
                "before": "OLD",
                "after": "NEW",
            }
        ],
        metadata={"test": "P0.1 false rollback regression"},
    )

    store.update("APPLYING")
    store.update("ROLLBACK_REQUIRED")

    manifest_before = store.manifest_path.read_bytes()
    manifest_hash_before = hashlib.sha256(manifest_before).hexdigest()
    file_before = probe.read_bytes()

    print("STATE BEFORE ATTEMPT:", store.load()["state"])
    print("MANIFEST SHA256 BEFORE:", manifest_hash_before)
    print("FILE BEFORE:", probe.read_text(encoding="utf-8"))

    rejected = False

    try:
        store.update("ROLLED_BACK")
    except JournalError as exc:
        rejected = True
        print("EXPECTED JournalError:", str(exc))

    manifest_after = store.manifest_path.read_bytes()
    manifest_hash_after = hashlib.sha256(manifest_after).hexdigest()
    file_after = probe.read_bytes()
    state_after = store.load()["state"]
    discovered = JournalStore.discover(root / "journals")

    print("DIRECT TRANSITION REJECTED:", rejected)
    print("STATE AFTER ATTEMPT:", state_after)
    print("MANIFEST SHA256 AFTER:", manifest_hash_after)
    print("MANIFEST BYTE-FOR-BYTE UNCHANGED:", manifest_before == manifest_after)
    print("FILE BYTE-FOR-BYTE UNCHANGED:", file_before == file_after)
    print("FILE AFTER:", probe.read_text(encoding="utf-8"))
    print("DISCOVER COUNT:", len(discovered))
    print("DISCOVERED STATES:", [item["state"] for item in discovered])

    checks = {
        "transition_rejected": rejected,
        "state_still_rollback_required": state_after == "ROLLBACK_REQUIRED",
        "manifest_unchanged": manifest_before == manifest_after,
        "file_unchanged": file_before == file_after,
        "journal_still_discoverable": (
            len(discovered) == 1
            and discovered[0]["state"] == "ROLLBACK_REQUIRED"
        ),
    }

    for name, passed in checks.items():
        print(f"CHECK {name}: {'PASS' if passed else 'FAIL'}")

    if not all(checks.values()):
        raise SystemExit("P0.1 REGRESSION TEST FAILED")

print("P0.1 FALSE ROLLBACK REGRESSION: PASS")
