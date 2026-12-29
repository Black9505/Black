import hashlib
import importlib.util
import json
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
    "p02_integration_candidate",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

JournalStore = module.JournalStore
JournalError = module.JournalError

valid_entries = [
    {"path": "safe/probe.txt", "before": "OLD", "after": "NEW"}
]
invalid_entries = [
    {"path": "../escape.txt", "before": "OLD", "after": "NEW"}
]

with tempfile.TemporaryDirectory(
    prefix="p02_integration_",
    dir=str(candidate.parent),
) as temporary:
    root = Path(temporary)

    # 1. create() must reject invalid entries before creating transaction dir.
    create_store = JournalStore(root / "create_case", "create_probe")
    try:
        create_store.create(invalid_entries)
    except JournalError:
        print("CREATE INVALID ENTRIES: REJECTED")
    else:
        raise AssertionError("create() accepted invalid entries")

    if create_store.directory.exists():
        raise AssertionError("create() created transaction directory on invalid input")

    print("CREATE REJECTION BEFORE DIRECTORY CREATION: PASS")

    # 2. update() must reject invalid entries without changing manifest bytes.
    update_root = root / "update_case"
    update_store = JournalStore(update_root, "update_probe")
    update_store.create(valid_entries)

    before_bytes = update_store.manifest_path.read_bytes()
    before_hash = hashlib.sha256(before_bytes).hexdigest()

    try:
        update_store.update("APPLYING", entries=invalid_entries)
    except JournalError:
        print("UPDATE INVALID ENTRIES: REJECTED")
    else:
        raise AssertionError("update() accepted invalid entries")

    after_bytes = update_store.manifest_path.read_bytes()
    after_hash = hashlib.sha256(after_bytes).hexdigest()

    if after_bytes != before_bytes or after_hash != before_hash:
        raise AssertionError("update() changed manifest after rejected input")

    loaded = update_store.load()
    if loaded["state"] != "PREPARED":
        raise AssertionError("state changed after rejected update")
    if loaded["entries"] != valid_entries:
        raise AssertionError("entries changed after rejected update")

    print("UPDATE REJECTION PRESERVES MANIFEST: PASS")

    # 3. Forge a manifest with invalid entries and a correctly recomputed
    #    unkeyed checksum. load() must reject it due to entry validation.
    forged_root = root / "forged_load_case"
    forged_store = JournalStore(forged_root, "forged_load")
    forged_store.create(valid_entries)

    document = forged_store.load()
    payload = {key: value for key, value in document.items() if key != "checksum"}
    payload["entries"] = invalid_entries
    forged = dict(payload)
    forged["checksum"] = hashlib.sha256(
        JournalStore._canonical(payload)
    ).hexdigest()

    forged_store.manifest_path.write_bytes(
        JournalStore._canonical(forged)
    )

    try:
        forged_store.load()
    except JournalError:
        print("LOAD FORGED INVALID ENTRIES: REJECTED")
    else:
        raise AssertionError("load() accepted forged invalid entries")

    print("LOAD VALIDATES ENTRIES BEFORE CHECKSUM ACCEPTANCE: PASS")

    # 4. discover() must propagate invalid manifest rejection.
    discover_root = root / "discover_case"
    discover_store = JournalStore(discover_root, "discover_probe")
    discover_store.create(valid_entries)

    document = discover_store.load()
    payload = {key: value for key, value in document.items() if key != "checksum"}
    payload["entries"] = invalid_entries
    forged = dict(payload)
    forged["checksum"] = hashlib.sha256(
        JournalStore._canonical(payload)
    ).hexdigest()

    discover_store.manifest_path.write_bytes(
        JournalStore._canonical(forged)
    )

    try:
        JournalStore.discover(discover_root)
    except JournalError:
        print("DISCOVER FORGED INVALID ENTRIES: REJECTED")
    else:
        raise AssertionError("discover() accepted forged invalid entries")

    print("DISCOVER VALIDATES MANIFEST ENTRIES: PASS")

print("P0.2 INTEGRATION VALIDATION TEST: PASS")
