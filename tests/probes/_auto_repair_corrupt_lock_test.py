import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CORE = ROOT / "app" / "core"
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"

sys.path.insert(0, str(CORE))

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def load_manager():
    spec = importlib.util.spec_from_file_location(
        "auto_repair_corrupt_lock_candidate", CANDIDATE
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.AutoRepairManager, module.AutoRepairError

def make_case(base, name, lock_bytes):
    case = base / name
    workspace = case / "workspace"
    backups = case / "backups"
    workspace.mkdir(parents=True)
    backups.mkdir()
    lock_file = case / "workspace.auto_repair.lock.json"
    lock_file.write_bytes(lock_bytes)
    return workspace, backups, lock_file

def check_case(Manager, AutoRepairError, workspace, backups, lock_file, label):
    original_bytes = lock_file.read_bytes()
    original_hash = sha256(original_bytes)

    manager = Manager(
        workspace_root=workspace,
        debugger=lambda role, prompt: "{}",
        backup_root=backups,
    )

    print(f"\n========== {label} ==========")
    print("LOCKED:", manager.locked)
    print("LOCK_PERSISTED:", manager.lock_persisted)
    print("LOCK_REASON:", manager.lock_reason)

    assert manager.locked is True
    assert manager.lock_persisted is False
    assert "invalid; fail-closed" in manager.lock_reason
    print("FAIL_CLOSED: PASS")

    blocked = False
    try:
        manager.prepare("demo", timeout=5)
    except AutoRepairError as exc:
        blocked = True
        print("PREPARE_BLOCK_REASON:", str(exc))

    assert blocked
    print("PREPARE_BLOCKED: PASS")

    after_bytes = lock_file.read_bytes()
    assert after_bytes == original_bytes
    assert sha256(after_bytes) == original_hash
    print("LOCK_NOT_OVERWRITTEN: PASS")
    print("LOCK_SHA256:", original_hash)

def main():
    Manager, AutoRepairError = load_manager()

    with tempfile.TemporaryDirectory(prefix="black_ai_corrupt_lock_") as temp:
        base = Path(temp)

        corrupt_workspace, corrupt_backups, corrupt_lock = make_case(
            base,
            "corrupt",
            b'{"schema_version": 1, "workspace": '
        )

        wrong_workspace, wrong_backups, wrong_lock = make_case(
            base,
            "tampered",
            json.dumps({
                "schema_version": 1,
                "workspace": str(base / "OTHER_WORKSPACE"),
                "reason": "CONTROLLED_TAMPER_TEST",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "attempts": 1,
            }).encode("utf-8"),
        )

        check_case(
            Manager, AutoRepairError,
            corrupt_workspace, corrupt_backups, corrupt_lock,
            "CASE 1: MALFORMED JSON",
        )

        check_case(
            Manager, AutoRepairError,
            wrong_workspace, wrong_backups, wrong_lock,
            "CASE 2: WORKSPACE TAMPERING",
        )

    print("\nCORRUPT_LOCK_SECURITY_TEST: PASS")

if __name__ == "__main__":
    main()

