import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import traceback
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
CANDIDATE = ROOT / "tests" / "_auto_repair_transaction_candidate.py"

CORE = ROOT / "app" / "core"
sys.path.insert(0, str(CORE))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def snapshot(root):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            result[str(path.relative_to(root))] = sha(path.read_bytes())
    return result

def require(condition, message):
    if not condition:
        raise AssertionError(message)

def main():
    require(CANDIDATE.is_file(), f"Candidate missing: {CANDIDATE}")

    spec = importlib.util.spec_from_file_location(
        "_isolated_transaction_candidate",
        CANDIDATE,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    AutoRepairManager = module.AutoRepairManager
    RepairPatch = module.RepairPatch

    temp_root = Path(tempfile.mkdtemp(prefix="black_ai_transaction_analyzer_"))
    workspace = temp_root / "workspace"
    backup_root = temp_root / "backups"
    project = workspace / "Demo"

    workspace.mkdir()
    backup_root.mkdir()
    project.mkdir()

    manager = AutoRepairManager(
        workspace_root=workspace,
        debugger=lambda *args: "",
        backup_root=backup_root,
        test_runner=object(),
        repair_patch=RepairPatch(workspace),
    )

    journal_dir = backup_root / ".transactions"

    # 1. Missing transaction directory must remain missing.
    empty_result = manager._analyze_pending_transaction_journals()
    require(empty_result["status"] == "EMPTY", "Missing directory should be EMPTY")
    require(not journal_dir.exists(), "Analyzer created a missing journal directory")
    print("EMPTY_DIRECTORY_READ_ONLY: PASS")

    def create_transaction(case_name, action, current_state):
        relative_path = f"{case_name}.txt"
        target = project / f"{case_name}.txt"

        original = f"ORIGINAL::{case_name}".encode("utf-8")
        patched = f"PATCHED::{case_name}".encode("utf-8")
        external = f"EXTERNAL::{case_name}".encode("utf-8")

        if current_state == "original":
            target.write_bytes(original)
        elif current_state == "patched":
            target.write_bytes(patched)
        elif current_state == "external":
            target.write_bytes(external)
        elif current_state == "missing":
            pass
        else:
            raise AssertionError(f"Unknown current_state: {current_state}")

        transaction_id = uuid.uuid4().hex
        session_name = (
            f"AUTO_REPAIR_Demo_{datetime.now().strftime('%Y%m%d_%H%M%S')}_"
            f"{uuid.uuid4().hex[:8]}"
        )
        session_dir = backup_root / session_name
        session_dir.mkdir()

        if action == "replace":
            backup_file = "001.bin"
            (session_dir / backup_file).write_bytes(original)
            manifest_change = {
                "path": relative_path,
                "original_exists": True,
                "backup_file": backup_file,
                "sha256": sha(original),
            }
            journal_change = {
                "path": relative_path,
                "action": "replace",
                "original_exists": True,
                "original_sha256": sha(original),
                "new_sha256": sha(patched),
                "backup_file": backup_file,
            }
        elif action == "create":
            manifest_change = {
                "path": relative_path,
                "original_exists": False,
                "backup_file": None,
                "sha256": None,
            }
            journal_change = {
                "path": relative_path,
                "action": "create",
                "original_exists": False,
                "original_sha256": None,
                "new_sha256": sha(patched),
                "backup_file": None,
            }
        else:
            raise AssertionError(f"Unknown action: {action}")

        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")

        manifest = {
            "format": 1,
            "project": "Demo",
            "created_at": timestamp,
            "changes": [manifest_change],
        }
        (session_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        journal = {
            "format": 1,
            "transaction_id": transaction_id,
            "project": "Demo",
            "session_name": session_name,
            "status": "APPLYING",
            "created_at": timestamp,
            "updated_at": timestamp,
            "changes": [journal_change],
        }

        journal_dir.mkdir(exist_ok=True)
        (journal_dir / f"{transaction_id}.json").write_text(
            json.dumps(journal, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        return transaction_id, target

    cases = [
        ("replace_original", "replace", "original", "ALREADY_ORIGINAL"),
        ("replace_patched", "replace", "patched", "RESTORE_REQUIRED"),
        ("replace_external", "replace", "external", "CONFLICT"),
        ("replace_missing", "replace", "missing", "CONFLICT"),
        ("create_patched", "create", "patched", "REMOVE_REQUIRED"),
        ("create_absent", "create", "missing", "ALREADY_ABSENT"),
    ]

    expected = {}
    for name, action, state, classification in cases:
        transaction_id, _ = create_transaction(name, action, state)
        expected[transaction_id] = classification

    before = snapshot(temp_root)

    result = manager._analyze_pending_transaction_journals()

    require(result["status"] == "CONFLICT", f"Unexpected overall status: {result['status']}")
    require(not result["issues"], f"Unexpected analyzer issues: {result['issues']}")
    require(len(result["transactions"]) == len(cases), "Unexpected transaction count")

    actual = {}
    for transaction in result["transactions"]:
        transaction_id = transaction["transaction_id"]
        require(transaction_id in expected, f"Unexpected transaction: {transaction_id}")
        require(len(transaction["entries"]) == 1, "Expected exactly one entry")
        actual[transaction_id] = transaction["entries"][0]["classification"]

    require(actual == expected, f"Classification mismatch:\nExpected: {expected}\nActual: {actual}")
    print("ALL_SIX_TRANSACTION_CLASSIFICATIONS: PASS")

    statuses = {t["status"] for t in result["transactions"]}
    require("CONFLICT" in statuses, "Conflict transaction status missing")
    require("RECOVERY_REQUIRED" in statuses, "Recovery-required status missing")
    require("ALREADY_RESTORED" in statuses, "Already-restored status missing")
    print("TRANSACTION_LEVEL_STATUSES: PASS")

    after = snapshot(temp_root)
    require(before == after, "Analyzer modified files in the temporary test tree")
    print("ANALYZER_READ_ONLY_CONTENT_CHECK: PASS")

    # 2. Unexpected temporary entry must be reported, not deleted.
    temp_entry = journal_dir / "unfinished.json.tmp"
    temp_entry.write_text("incomplete", encoding="utf-8")
    before_issue_scan = snapshot(temp_root)

    issue_result = manager._analyze_pending_transaction_journals()

    require(issue_result["status"] == "ISSUES", "Temporary entry should produce ISSUES")
    require(
        any(i["code"] == "UNEXPECTED_TRANSACTION_TEMP" for i in issue_result["issues"]),
        "Expected UNEXPECTED_TRANSACTION_TEMP issue",
    )
    require(temp_entry.exists(), "Analyzer deleted the temporary entry")
    require(
        before_issue_scan == snapshot(temp_root),
        "Analyzer modified files while reporting temporary entry",
    )
    print("TEMP_ENTRY_REPORTED_NOT_DELETED: PASS")

    # 3. Adversarial journal validation: malformed JSON, duplicate keys, traversal.
    malformed_id = uuid.uuid4().hex
    duplicate_id = uuid.uuid4().hex

    (journal_dir / f"{malformed_id}.json").write_text(
        '{"format":',
        encoding="utf-8",
    )

    (journal_dir / f"{duplicate_id}.json").write_text(
        '{"format":1,"format":1}',
        encoding="utf-8",
    )

    traversal_id, _ = create_transaction(
        "traversal_probe",
        "replace",
        "original",
    )

    traversal_path = journal_dir / f"{traversal_id}.json"
    traversal_document = json.loads(
        traversal_path.read_text(encoding="utf-8")
    )
    traversal_document["changes"][0]["path"] = "../outside.txt"
    traversal_path.write_text(
        json.dumps(traversal_document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    before_adversarial_scan = snapshot(temp_root)

    adversarial_result = manager._analyze_pending_transaction_journals()

    issue_paths = {
        Path(issue["path"]).name
        for issue in adversarial_result["issues"]
    }

    require(
        f"{malformed_id}.json" in issue_paths,
        "Malformed JSON journal was not reported",
    )
    require(
        f"{duplicate_id}.json" in issue_paths,
        "Duplicate-key journal was not reported",
    )
    require(
        f"{traversal_id}.json" in issue_paths,
        "Path traversal journal was not reported",
    )
    require(
        adversarial_result["status"] == "ISSUES",
        "Adversarial journals should produce ISSUES",
    )
    require(
        before_adversarial_scan == snapshot(temp_root),
        "Analyzer modified files during adversarial validation",
    )

    print("MALFORMED_JSON_REJECTED: PASS")
    print("DUPLICATE_JSON_KEYS_REJECTED: PASS")
    print("PATH_TRAVERSAL_REJECTED: PASS")
    print("ADVERSARIAL_SCAN_READ_ONLY: PASS")
    # 4. Path validation boundary tests.
    validator = manager.repair_patch._validate_relative_path

    invalid_paths = [
        "../escape.txt",
        "folder/../../escape.txt",
        "/absolute.txt",
        "C:drive.txt",
        "folder\\file.txt",
        "bad:name.txt",
        "trailingdot.",
        "name\t.txt",
        "CON.txt",
        "folder/\x00name.txt",
    ]

    for value in invalid_paths:
        try:
            validator(value)
        except Exception:
            continue
        raise AssertionError(f"Unsafe relative path was accepted: {value!r}")

    valid_path = validator("nested/ordinary.txt")
    require(
        str(valid_path) == "nested/ordinary.txt",
        "Valid canonical relative path was rejected or changed",
    )
    print("RELATIVE_PATH_BOUNDARIES: PASS")

    # 5. Project root must be a direct child of workspace.
    outside_project = temp_root / "OutsideProject"
    outside_project.mkdir()

    nested_project = project / "NestedProject"
    nested_project.mkdir()

    try:
        manager.repair_patch._get_project_root(outside_project)
    except Exception:
        pass
    else:
        raise AssertionError("Project outside workspace was accepted")

    try:
        manager.repair_patch._get_project_root(nested_project)
    except Exception:
        pass
    else:
        raise AssertionError("Nested project was accepted")

    require(
        manager.repair_patch._get_project_root(project) == project.resolve(),
        "Valid direct-child project root was rejected",
    )
    print("PROJECT_ROOT_BOUNDARIES: PASS")

    # 6. Symlink project root must be rejected when the OS permits creating one.
    link_project = workspace / "LinkedProject"
    symlink_supported = False

    try:
        os.symlink(outside_project, link_project, target_is_directory=True)
        symlink_supported = True
    except (OSError, NotImplementedError):
        print("PROJECT_ROOT_SYMLINK_TEST: SKIPPED (symlink creation unavailable)")

    if symlink_supported:
        try:
            manager.repair_patch._get_project_root(link_project)
        except Exception:
            print("PROJECT_ROOT_SYMLINK_REJECTED: PASS")
        else:
            raise AssertionError("Symlink project root was accepted")

    print("PATH_BOUNDARY_TESTS: PASS")
    print("ISOLATED_TRANSACTION_ANALYZER_TEST: PASS")
    print(f"TEMP_TEST_ROOT: {temp_root}")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("ISOLATED_TRANSACTION_ANALYZER_TEST: FAIL")
        raise




