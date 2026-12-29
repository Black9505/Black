import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CORE = ROOT / "app" / "core"
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
sys.path.insert(0, str(CORE))

def load_manager():
    spec = importlib.util.spec_from_file_location(
        "auto_repair_lock_path_candidate", CANDIDATE
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.AutoRepairManager, module.AutoRepairError

def create_environment(base, name):
    case = base / name
    workspace = case / "workspace"
    backups = case / "backups"
    case.mkdir()
    workspace.mkdir()
    backups.mkdir()
    lock = case / "workspace.auto_repair.lock.json"
    return workspace, backups, lock

def verify_blocked(Manager, AutoRepairError, workspace, backups, label):
    manager = Manager(
        workspace_root=workspace,
        debugger=lambda role, prompt: "{}",
        backup_root=backups,
    )

    print("\n==========", label, "==========")
    print("LOCKED:", manager.locked)
    print("LOCK_PERSISTED:", manager.lock_persisted)
    print("LOCK_REASON:", manager.lock_reason)

    assert manager.locked is True
    assert manager.lock_persisted is False
    print("FAIL_CLOSED: PASS")

    blocked = False
    try:
        manager.prepare("demo", timeout=5)
    except AutoRepairError as exc:
        blocked = True
        print("PREPARE_BLOCK_REASON:", str(exc))

    assert blocked
    print("PREPARE_BLOCKED: PASS")
    return manager

def main():
    Manager, AutoRepairError = load_manager()

    with tempfile.TemporaryDirectory(prefix="black_ai_lock_path_") as temp:
        base = Path(temp)

        # CASE 1: A directory occupies the lock-file path.
        workspace, backups, lock = create_environment(base, "directory_case")
        lock.mkdir()
        marker = lock / "keep.txt"
        marker.write_text("DO_NOT_DELETE", encoding="utf-8")

        verify_blocked(
            Manager, AutoRepairError,
            workspace, backups,
            "CASE 1: DIRECTORY INSTEAD OF LOCK FILE",
        )

        assert lock.is_dir()
        assert marker.read_text(encoding="utf-8") == "DO_NOT_DELETE"
        print("DIRECTORY_PRESERVED: PASS")

        # CASE 2: A symlink occupies the lock-file path.
        workspace, backups, lock = create_environment(base, "symlink_case")
        target = base / "external_lock_target.json"
        target_bytes = b'{"external":"DO_NOT_MODIFY"}'
        target.write_bytes(target_bytes)

        try:
            lock.symlink_to(target)

            assert lock.is_symlink()
            verify_blocked(
                Manager, AutoRepairError,
                workspace, backups,
                "CASE 2: SYMLINK INSTEAD OF LOCK FILE",
            )

            assert lock.is_symlink()
            assert target.read_bytes() == target_bytes
            print("SYMLINK_PRESERVED: PASS")
            print("SYMLINK_TARGET_UNCHANGED: PASS")

        except (OSError, NotImplementedError) as exc:
            if lock.is_symlink():
                raise
            print("\nSYMLINK_TEST_SKIPPED: Windows did not allow symlink creation")
            print("SYMLINK_SKIP_REASON:", str(exc))

    print("\nLOCK_PATH_SECURITY_TEST: PASS")

if __name__ == "__main__":
    main()
