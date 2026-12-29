import hashlib
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

probe = Path(__file__).parent
module_path = probe / "repair_patch_acl_lazy_v4_localfree_experimental.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_acl_create_test", module_path
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

def get_sddl(path):
    escaped = str(path).replace("'", "''")
    command = f"(Get-Acl -LiteralPath '{escaped}').Sddl"
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            command,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Get-Acl failed: " + result.stderr.strip()
        )
    return result.stdout.strip()

def make_patch(*names):
    return {
        "version": 1,
        "project": "ProjectProbe",
        "changes": [
            {
                "path": name,
                "action": "create",
                "expected_sha256": None,
                "content": "CREATED-" + name,
            }
            for name in names
        ],
    }

def make_project(base, name):
    workspace = base / name
    project = workspace / "ProjectProbe"
    project.mkdir(parents=True)
    return workspace, project

base = Path(tempfile.mkdtemp(prefix="CreateAclProbe_", dir=probe))
print("WORKSPACE:", base)

passed = []

# TEST 1: New file inherits the same ACL as a normal sibling file.
print("\n=== TEST 1: CREATE ACL INHERITANCE ===")
workspace, project = make_project(base, "Inheritance")
sentinel = project / "sentinel.txt"
sentinel.write_text("SENTINEL", encoding="utf-8")

engine = RepairPatch(workspace)
engine.apply(
    project,
    make_patch("created.txt"),
    backup_callback=lambda *args: None,
)

created = project / "created.txt"
sentinel_sddl = get_sddl(sentinel)
created_sddl = get_sddl(created)

acl_equal = sentinel_sddl == created_sddl
content_ok = created.read_text(encoding="utf-8") == "CREATED-created.txt"

print("SIBLING SDDL EQUAL:", acl_equal)
print("CREATED CONTENT OK:", content_ok)
print("SENTINEL SDDL:", sentinel_sddl)
print("CREATED SDDL:", created_sddl)

passed.append(acl_equal and content_ok)
print("TEST 1:", "PASS" if passed[-1] else "FAIL")

# TEST 2: Rollback removes a file created before a later create failure.
print("\n=== TEST 2: CREATE ROLLBACK ===")
workspace, project = make_project(base, "Rollback")
original_create = RepairPatch._create_exclusive
calls = {"count": 0}

def fail_second_create(target, data, on_created):
    calls["count"] += 1
    if calls["count"] == 2:
        raise OSError("INJECTED_SECOND_CREATE_FAILURE")
    return original_create(target, data, on_created)

RepairPatch._create_exclusive = staticmethod(fail_second_create)
error = None

try:
    RepairPatch(workspace).apply(
        project,
        make_patch("first.txt", "second.txt"),
        backup_callback=lambda *args: None,
    )
except Exception as exc:
    error = str(exc)
finally:
    RepairPatch._create_exclusive = staticmethod(original_create)

first_exists = (project / "first.txt").exists()
second_exists = (project / "second.txt").exists()

print("INJECTED FAILURE:", error)
print("FIRST FILE REMOVED:", not first_exists)
print("SECOND FILE ABSENT:", not second_exists)

passed.append(
    error is not None
    and "rollback completed" in error.lower()
    and not first_exists
    and not second_exists
)
print("TEST 2:", "PASS" if passed[-1] else "FAIL")

# TEST 3: Rollback refuses to delete an externally substituted file.
print("\n=== TEST 3: EXTERNAL REPLACEMENT PROTECTION ===")
workspace, project = make_project(base, "ExternalReplacement")
calls = {"count": 0}
external_target = project / "first.txt"

def replace_externally_then_fail(target, data, on_created):
    calls["count"] += 1
    if calls["count"] == 2:
        external_temp = project / "external.tmp"
        external_temp.write_text(
            "EXTERNAL-CONTENT", encoding="utf-8"
        )
        os.replace(external_temp, external_target)
        raise OSError("INJECTED_SECOND_CREATE_FAILURE")
    return original_create(target, data, on_created)

RepairPatch._create_exclusive = staticmethod(
    replace_externally_then_fail
)
error = None

try:
    RepairPatch(workspace).apply(
        project,
        make_patch("first.txt", "second.txt"),
        backup_callback=lambda *args: None,
    )
except Exception as exc:
    error = str(exc)
finally:
    RepairPatch._create_exclusive = staticmethod(original_create)

external_content = (
    external_target.read_text(encoding="utf-8")
    if external_target.exists()
    else None
)
second_exists = (project / "second.txt").exists()

print("APPLY/ROLLBACK ERROR:", error)
print("EXTERNAL CONTENT PRESERVED:", external_content == "EXTERNAL-CONTENT")
print("SECOND FILE ABSENT:", not second_exists)

passed.append(
    error is not None
    and "rollback was incomplete" in error.lower()
    and external_content == "EXTERNAL-CONTENT"
    and not second_exists
)
print("TEST 3:", "PASS" if passed[-1] else "FAIL")

print("\n=== FINAL RESULT ===")
print("PASSED:", sum(passed), "/", len(passed))

if all(passed):
    print("RESULT: PASS — CREATE ACL AND ROLLBACK CONTRACT")
    sys.exit(0)

print("RESULT: FAIL — REVIEW REQUIRED")
sys.exit(20)