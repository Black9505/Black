import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CORE = ROOT / "app" / "core"
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"

sys.path.insert(0, str(CORE))

spec = importlib.util.spec_from_file_location(
    "registry_candidate_crash_test", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
AutoRepairManager = module.AutoRepairManager


def make_manager(workspace_root, backups):
    return AutoRepairManager(
        workspace_root=workspace_root,
        debugger=lambda role, prompt: "{}",
        backup_root=backups,
    )


def sha(data):
    return hashlib.sha256(data).hexdigest()


def worker(workspace_root, project_path, backups, marker):
    workspace_root = Path(workspace_root)
    workspace = Path(project_path)
    backups = Path(backups)
    marker = Path(marker)

    manager = make_manager(workspace_root, backups)
    patcher = manager.repair_patch

    old_one = (workspace / "one.txt").read_bytes()
    old_two = (workspace / "two.txt").read_bytes()

    patch = {
        "version": 1,
        "project": workspace.name,
        "changes": [
            {
                "path": "one.txt",
                "action": "replace",
                "expected_sha256": sha(old_one),
                "content": "FIRST_FILE_NEW_CONTENT\n",
            },
            {
                "path": "two.txt",
                "action": "replace",
                "expected_sha256": sha(old_two),
                "content": "SECOND_FILE_NEW_CONTENT\n",
            },
        ],
    }

    prepared = patcher._validate_patch(workspace, patch)
    session_dir, backup_callback = manager._create_backup_session(
        workspace.name, prepared
    )

    original_replace = patcher._atomic_replace

    def stop_after_first_replace(target, data):
        original_replace(target, data)
        marker.write_text(str(session_dir), encoding="utf-8")

        while True:
            time.sleep(1)

    patcher._atomic_replace = stop_after_first_replace

    patcher.apply(workspace, patch, backup_callback)
    raise RuntimeError("CRASH_TEST_DID_NOT_STOP_AFTER_FIRST_REPLACE")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        if len(sys.argv) != 6:
            raise RuntimeError("INVALID_WORKER_ARGUMENT_COUNT")
        worker(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
        return

    temp = Path(tempfile.mkdtemp(prefix="BLACK_AI_CRASH_TEST_"))
    workspace_root = temp / "workspace"
    workspace = workspace_root / "PROJECT_A"
    backups = temp / "backups"
    marker = temp / "first_replace_completed.marker"
    worker_log = temp / "worker.log"

    workspace_root.mkdir()
    workspace.mkdir()
    backups.mkdir()

    old_one = b"FIRST_FILE_OLD_CONTENT\n"
    old_two = b"SECOND_FILE_OLD_CONTENT\n"

    (workspace / "one.txt").write_bytes(old_one)
    (workspace / "two.txt").write_bytes(old_two)

    print("TEMP_ROOT:", temp)
    print("WORKSPACE_ROOT:", workspace_root)
    print("PROJECT:", workspace)
    print("BACKUP_ROOT:", backups)

    with worker_log.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                str(workspace_root),
                str(workspace),
                str(backups),
                str(marker),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )

        deadline = time.monotonic() + 45

        while time.monotonic() < deadline:
            if marker.exists() or process.poll() is not None:
                break
            time.sleep(0.1)

        if not marker.exists():
            if process.poll() is None:
                process.kill()
                process.wait()

            print("WORKER_LOG:")
            print(worker_log.read_text(encoding="utf-8", errors="replace"))
            raise RuntimeError("WORKER_FAILED_TO_REACH_FIRST_REPLACE_MARKER")

        session_dir = Path(marker.read_text(encoding="utf-8").strip())

        print("FIRST_REPLACE_MARKER: CONFIRMED")
        print("BACKUP_SESSION:", session_dir)

        process.kill()
        process.wait(timeout=10)

    print("WORKER_EXIT_CODE:", process.returncode)

    first = (workspace / "one.txt").read_bytes()
    second = (workspace / "two.txt").read_bytes()

    first_ok = first == b"FIRST_FILE_NEW_CONTENT\n"
    second_ok = second == old_two

    print("FIRST_FILE_REPLACED:", "PASS" if first_ok else "FAIL")
    print("SECOND_FILE_UNTOUCHED:", "PASS" if second_ok else "FAIL")

    manifest_path = session_dir / "manifest.json"
    manifest_ok = manifest_path.is_file()
    backup_ok = False

    if manifest_ok:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest.get("changes", [])
        backup_ok = len(entries) == 2

        expected_files = {
            "one.txt": old_one,
            "two.txt": old_two,
        }

        for entry in entries:
            name = entry.get("backup_file")
            backup_path = session_dir / name if name else None

            if backup_path is None or not backup_path.is_file():
                backup_ok = False
                continue

            data = backup_path.read_bytes()

            if sha(data) != entry.get("sha256"):
                backup_ok = False

            if expected_files.get(entry.get("path")) != data:
                backup_ok = False

    print("MANIFEST_EXISTS:", "PASS" if manifest_ok else "FAIL")
    print("BOTH_BACKUPS_MATCH_ORIGINALS:", "PASS" if backup_ok else "FAIL")

    audit_manager = make_manager(workspace_root, backups)
    audit_result = audit_manager.audit_backup_sessions()
    print("AUDIT_RESULT:", repr(audit_result))

    print("TEMP_DATA_RETAINED_FOR_INSPECTION:", temp)
    print("PRODUCTION_FILES_MODIFIED: NO")

    if not all((first_ok, second_ok, manifest_ok, backup_ok)):
        raise RuntimeError("CRASH_RECOVERY_TEST_FAILED")

    print("CRASH_DURING_REAL_PATCH_APPLY: PASS")
    print("NOTE: Backup integrity verified; automatic restoration not tested.")


if __name__ == "__main__":
    main()
