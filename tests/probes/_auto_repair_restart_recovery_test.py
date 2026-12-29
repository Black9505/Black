import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CANDIDATE = ROOT / "tests" / "_auto_repair_registry_candidate.py"
CORE = ROOT / "app" / "core"

sys.path.insert(0, str(CORE))

spec = importlib.util.spec_from_file_location(
    "restart_recovery_candidate", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
AutoRepairManager = module.AutoRepairManager

OLD_ONE = b"FIRST_FILE_OLD_CONTENT\n"
OLD_TWO = b"SECOND_FILE_OLD_CONTENT\n"
NEW_ONE = b"FIRST_FILE_NEW_CONTENT\n"
NEW_TWO = b"SECOND_FILE_NEW_CONTENT\n"
EXTERNAL = b"EXTERNAL_PROCESS_CHANGED_THIS_FILE\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_manager(workspace_root, backups):
    return AutoRepairManager(
        workspace_root=workspace_root,
        debugger=lambda role, prompt: "{}",
        backup_root=backups,
    )


def crash_worker(workspace_root, project_path, backups, marker):
    workspace_root = Path(workspace_root)
    project = Path(project_path)
    backups = Path(backups)
    marker = Path(marker)

    manager = make_manager(workspace_root, backups)
    patcher = manager.repair_patch

    patch = {
        "version": 1,
        "project": project.name,
        "changes": [
            {
                "path": "one.txt",
                "action": "replace",
                "expected_sha256": sha(OLD_ONE),
                "content": NEW_ONE.decode("utf-8"),
            },
            {
                "path": "two.txt",
                "action": "replace",
                "expected_sha256": sha(OLD_TWO),
                "content": NEW_TWO.decode("utf-8"),
            },
        ],
    }

    prepared = patcher._validate_patch(project, patch)
    session_dir, backup_callback = manager._create_backup_session(
        project.name, prepared
    )

    original_replace = patcher._atomic_replace

    def stop_after_first_replace(target, data):
        original_replace(target, data)
        marker.write_text(str(session_dir), encoding="utf-8")
        while True:
            time.sleep(1)

    patcher._atomic_replace = stop_after_first_replace
    patcher.apply(project, patch, backup_callback)


def recovery_worker(workspace_root, project_path, backups, session):
    workspace_root = Path(workspace_root)
    project = Path(project_path)
    backups = Path(backups)
    session = Path(session)

    manager = make_manager(workspace_root, backups)
    patcher = manager.repair_patch

    # Strictly validate the saved backup session first.
    validation = manager._validate_backup_session(
        session,
        project_name=project.name,
    )
    if validation.get("valid") is not True:
        raise RuntimeError("BACKUP_SESSION_VALIDATION_FAILED")

    manifest = json.loads(
        (session / "manifest.json").read_text(encoding="utf-8")
    )

    # These expected hashes are known to this isolated test harness.
    # Production recovery needs a durable journal containing them.
    expected_new = {
        "one.txt": sha(NEW_ONE),
        "two.txt": sha(NEW_TWO),
    }

    restore_plan = []
    already_original = []

    # Preflight EVERY entry before writing anything.
    for entry in manifest["changes"]:
        relative = entry["path"]
        if entry["original_exists"] is not True:
            raise RuntimeError("UNSUPPORTED_CREATE_ENTRY")

        backup_name = entry["backup_file"]
        backup_data = (session / backup_name).read_bytes()

        if sha(backup_data) != entry["sha256"]:
            raise RuntimeError("BACKUP_HASH_MISMATCH")

        target = patcher._safe_target(
            project,
            PurePosixPath(relative),
        )
        patcher._assert_no_links(target)

        if not target.is_file():
            raise RuntimeError("TARGET_MISSING_OR_NOT_FILE:" + relative)

        current = target.read_bytes()
        current_hash = sha(current)

        if current_hash == entry["sha256"]:
            already_original.append(relative)
            continue

        if current_hash != expected_new.get(relative):
            raise RuntimeError("RECOVERY_CONFLICT:" + relative)

        restore_plan.append((relative, target, backup_data))

    # No writes occur until all entries pass preflight.
    for relative, target, backup_data in restore_plan:
        patcher._assert_no_links(target)
        if sha(target.read_bytes()) not in (
            expected_new.get(relative),
            sha(backup_data),
        ):
            raise RuntimeError("TARGET_CHANGED_DURING_RECOVERY:" + relative)

    for relative, target, backup_data in restore_plan:
        patcher._atomic_replace(target, backup_data)

    for relative, target, backup_data in restore_plan:
        if target.read_bytes() != backup_data:
            raise RuntimeError("RESTORE_VERIFICATION_FAILED:" + relative)

    print("RESTORED_FILES:", [item[0] for item in restore_plan])
    print("ALREADY_ORIGINAL:", already_original)
    print("RECOVERY_PROTOTYPE: PASS")


def run_child(args, log_path):
    with open(log_path, "w", encoding="utf-8") as log:
        return subprocess.run(
            [sys.executable, str(Path(__file__).resolve())] + args,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=30,
        )


def create_crashed_case(label):
    temp = Path(tempfile.mkdtemp(prefix="BLACK_AI_RESTART_" + label + "_"))
    workspace_root = temp / "workspace"
    project = workspace_root / "PROJECT_A"
    backups = temp / "backups"
    marker = temp / "marker.txt"

    workspace_root.mkdir()
    project.mkdir()
    backups.mkdir()

    (project / "one.txt").write_bytes(OLD_ONE)
    (project / "two.txt").write_bytes(OLD_TWO)

    log_path = temp / "crash_worker.log"

    with open(log_path, "w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--crash",
                str(workspace_root),
                str(project),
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
            raise RuntimeError(
                "CRASH_WORKER_FAILED:\n" +
                log_path.read_text(encoding="utf-8", errors="replace")
            )

        session = Path(marker.read_text(encoding="utf-8").strip())
        process.kill()
        process.wait(timeout=10)

    if (project / "one.txt").read_bytes() != NEW_ONE:
        raise RuntimeError("FIRST_FILE_WAS_NOT_REPLACED")
    if (project / "two.txt").read_bytes() != OLD_TWO:
        raise RuntimeError("SECOND_FILE_WAS_CHANGED")

    print("CRASH_SIMULATION:", label, "PASS")
    return temp, workspace_root, project, backups, session


def main():
    if len(sys.argv) > 1:
        mode = sys.argv[1]

        if mode == "--crash":
            crash_worker(*sys.argv[2:])
            return

        if mode == "--recover":
            recovery_worker(*sys.argv[2:])
            return

        raise RuntimeError("UNKNOWN_WORKER_MODE")

    print("========== SCENARIO 1: NORMAL RESTART RECOVERY ==========")

    temp, workspace_root, project, backups, session = create_crashed_case(
        "NORMAL"
    )

    log = temp / "recovery.log"
    result = run_child(
        [
            "--recover",
            str(workspace_root),
            str(project),
            str(backups),
            str(session),
        ],
        log,
    )

    print("RECOVERY_WORKER_EXIT:", result.returncode)
    print(log.read_text(encoding="utf-8", errors="replace"))

    normal_ok = (
        result.returncode == 0
        and (project / "one.txt").read_bytes() == OLD_ONE
        and (project / "two.txt").read_bytes() == OLD_TWO
    )
    print("NORMAL_RESTART_RESTORES_ORIGINALS:", "PASS" if normal_ok else "FAIL")

    print("\n========== SCENARIO 2: EXTERNAL CHANGE CONFLICT ==========")

    temp2, workspace_root2, project2, backups2, session2 = create_crashed_case(
        "CONFLICT"
    )

    # Simulate an unrelated process changing the already patched file.
    (project2 / "one.txt").write_bytes(EXTERNAL)

    log2 = temp2 / "recovery.log"
    result2 = run_child(
        [
            "--recover",
            str(workspace_root2),
            str(project2),
            str(backups2),
            str(session2),
        ],
        log2,
    )

    recovery_output = log2.read_text(
        encoding="utf-8",
        errors="replace",
    )

    print("CONFLICT_WORKER_EXIT:", result2.returncode)
    print(recovery_output)

    conflict_ok = (
        result2.returncode != 0
        and "RECOVERY_CONFLICT:one.txt" in recovery_output
        and (project2 / "one.txt").read_bytes() == EXTERNAL
        and (project2 / "two.txt").read_bytes() == OLD_TWO
    )

    print("EXTERNAL_CHANGE_NOT_OVERWRITTEN:", "PASS" if conflict_ok else "FAIL")

    print("\n========== SUMMARY ==========")
    print("NORMAL_RESTART_RECOVERY:", "PASS" if normal_ok else "FAIL")
    print("CONFLICT_PROTECTION:", "PASS" if conflict_ok else "FAIL")
    print("PRODUCTION_FILES_MODIFIED: NO")
    print("PROTOTYPE_ONLY: YES")
    print("TEMP_NORMAL:", temp)
    print("TEMP_CONFLICT:", temp2)

    if not normal_ok or not conflict_ok:
        raise RuntimeError("RESTART_RECOVERY_PROTOTYPE_FAILED")

    print("RESTART_RECOVERY_PROTOTYPE_TEST: PASS")


if __name__ == "__main__":
    main()
