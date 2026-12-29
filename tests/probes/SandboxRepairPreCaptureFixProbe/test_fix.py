import hashlib
import importlib.util
import sys
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM\app\core\repair_patch.py")
probe = Path(__file__).parent
experimental = probe / "repair_patch_experimental.py"

code = source.read_text(encoding="utf-8")

old_atomic = (
    "            os.replace(temporary, target)\n"
    "            temporary = None"
)
new_atomic = (
    "            identity = RepairPatch._file_identity(temporary)\n"
    "            os.replace(temporary, target)\n"
    "            temporary = None\n"
    "            return identity"
)

old_apply = (
    '                    self._atomic_replace(target, item["data"])\n'
    '                    item["applied_identity"] = self._file_identity(target)'
)
new_apply = (
    '                    item["applied_identity"] = '
    'self._atomic_replace(target, item["data"])'
)

if code.count(old_atomic) != 1:
    print("ABORT: atomic replacement pattern mismatch")
    sys.exit(10)

if code.count(old_apply) != 1:
    print("ABORT: apply replacement pattern mismatch")
    sys.exit(11)

code = code.replace(old_atomic, new_atomic, 1)
code = code.replace(old_apply, new_apply, 1)
experimental.write_text(code, encoding="utf-8")

spec = importlib.util.spec_from_file_location(
    "repair_patch_experimental", experimental
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
PatchApplyError = module.PatchApplyError
original_create = RepairPatch._create_exclusive

def make_patch(original):
    return {
        "version": 1,
        "project": "ProjectProbe",
        "changes": [
            {
                "path": "sample.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    original.encode("utf-8")
                ).hexdigest(),
                "content": "REPLACEMENT-CONTENT",
            },
            {
                "path": "second.txt",
                "action": "create",
                "expected_sha256": None,
                "content": "SECOND-FILE",
            },
        ],
    }

def run_scenario(name, external_change):
    workspace = probe / name / "workspace"
    project = workspace / "ProjectProbe"
    project.mkdir(parents=True, exist_ok=True)

    target = project / "sample.txt"
    original = "ORIGINAL-CONTENT"
    target.write_text(original, encoding="utf-8")

    def injected_create_failure(*args, **kwargs):
        if external_change:
            external_temp = project / "external.tmp"
            external_temp.write_text(
                "EXTERNAL-CONTENT", encoding="utf-8"
            )
            target_external = project / "external-ready.txt"
            external_temp.replace(target_external)
            target_external.replace(target)
            print("EXTERNAL REPLACEMENT INJECTED")

        print("INJECTED FAILURE: second file creation")
        raise OSError("INJECTED_SECOND_FILE_FAILURE")

    RepairPatch._create_exclusive = staticmethod(
        injected_create_failure
    )

    error = None

    try:
        engine = RepairPatch(workspace)
        engine.apply(
            project,
            make_patch(original),
            backup_callback=lambda *args: None,
        )
    except Exception as exc:
        error = str(exc)
        print("APPLY ERROR:", error)

    actual = target.read_text(encoding="utf-8")
    second_exists = (project / "second.txt").exists()

    print("TARGET CONTENT:", actual)
    print("SECOND FILE EXISTS:", second_exists)

    if not external_change:
        passed = (
            actual == original
            and not second_exists
            and error is not None
        )
        print(
            "SCENARIO 1:",
            "PASS — ORIGINAL RESTORED" if passed
            else "FAIL — ORIGINAL NOT RESTORED"
        )
    else:
        passed = (
            actual == "EXTERNAL-CONTENT"
            and not second_exists
            and error is not None
            and "rollback was incomplete" in error.lower()
        )
        print(
            "SCENARIO 2:",
            "PASS — EXTERNAL FILE PROTECTED" if passed
            else "FAIL — EXTERNAL CHANGE NOT PROTECTED"
        )

    return passed

result1 = run_scenario("Scenario1_NormalRollback", False)
RepairPatch._create_exclusive = staticmethod(original_create)

print("\n=== EXTERNAL MODIFICATION TEST ===")
result2 = run_scenario("Scenario2_ExternalChange", True)
RepairPatch._create_exclusive = staticmethod(original_create)

print("\n=== FINAL RESULT ===")
print("NORMAL ROLLBACK:", result1)
print("EXTERNAL PROTECTION:", result2)

if result1 and result2:
    print("RESULT: PASS — BOTH SCENARIOS")
    sys.exit(0)

print("RESULT: FAIL — REVIEW REQUIRED")
sys.exit(20)