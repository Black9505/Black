import hashlib
import importlib.util
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "fb1a271061a344b96ff052372661b71ac31c45e4678d74374357f3b72f23455f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)
if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p02_load_mutability_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore

with tempfile.TemporaryDirectory(
    prefix="p02_load_mutability_",
    dir=str(candidate.parent),
) as temporary:
    store = JournalStore(Path(temporary), "load_mutable_probe")

    store.create(
        [{"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}],
        {
            "options": {"mode": "safe"},
            "labels": ["one", "two"],
        },
    )

    first = store.load()
    original_hash = hashlib.sha256(
        store.manifest_path.read_bytes()
    ).hexdigest()

    first["entries"][0]["path"] = "../changed.txt"
    first["metadata"]["options"]["mode"] = "changed"
    first["metadata"]["labels"].append("three")

    second = store.load()

    current_hash = hashlib.sha256(
        store.manifest_path.read_bytes()
    ).hexdigest()

    print("FIRST LOAD AFTER MUTATION:", first)
    print("SECOND LOAD:", second)
    print("MANIFEST HASH BEFORE:", original_hash)
    print("MANIFEST HASH AFTER: ", current_hash)

    if second["entries"] != [
        {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
    ]:
        raise AssertionError("Second load entries were unexpectedly changed")

    if second["metadata"] != {
        "options": {"mode": "safe"},
        "labels": ["one", "two"],
    }:
        raise AssertionError("Second load metadata was unexpectedly changed")

    if original_hash != current_hash:
        raise AssertionError("Mutating load result changed manifest bytes")

    print("LOAD RESULT ISOLATION: PASS")
    print("PERSISTED MANIFEST UNCHANGED: PASS")

print("LOAD MUTABILITY PROBE: COMPLETE")
