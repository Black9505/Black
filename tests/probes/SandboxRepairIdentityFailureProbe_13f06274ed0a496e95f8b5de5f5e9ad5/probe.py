import hashlib
import sys
from pathlib import Path

sys.path.insert(0, r"D:\BLACK_AI_DEV_TEAM\app\core")

from repair_patch import RepairPatch, PatchApplyError

workspace = Path(sys.argv[1])
project = workspace / "ProjectProbe"
project.mkdir()

target = project / "sample.txt"
original = "ORIGINAL-CONTENT"
replacement = "REPLACEMENT-CONTENT"
target.write_text(original, encoding="utf-8")

state = {
    "replaced": False,
    "identity_failure_injected": False,
}

real_atomic_replace = RepairPatch._atomic_replace
real_file_identity = RepairPatch._file_identity

def injected_atomic_replace(path, data):
    result = real_atomic_replace(path, data)
    if Path(path) == target:
        state["replaced"] = True
        print("ATOMIC REPLACE: SUCCESS")
    return result

def injected_file_identity(path):
    if state["replaced"] and not state["identity_failure_injected"]:
        state["identity_failure_injected"] = True
        print("INJECTED FAILURE: _file_identity after replacement")
        raise OSError("INJECTED_IDENTITY_FAILURE")
    return real_file_identity(path)

RepairPatch._atomic_replace = staticmethod(injected_atomic_replace)
RepairPatch._file_identity = staticmethod(injected_file_identity)

patch = {
    "version": 1,
    "project": "ProjectProbe",
    "changes": [{
        "path": "sample.txt",
        "action": "replace",
        "expected_sha256": hashlib.sha256(
            original.encode("utf-8")
        ).hexdigest(),
        "content": replacement,
    }],
}

caught = None

try:
    engine = RepairPatch(workspace)
    engine.apply(
        project,
        patch,
        backup_callback=lambda *args: None,
    )
except PatchApplyError as exc:
    caught = str(exc)
    print("PATCH APPLY ERROR:", caught)
except Exception as exc:
    caught = repr(exc)
    print("UNEXPECTED ERROR:", caught)

actual = target.read_text(encoding="utf-8")

print("IDENTITY FAILURE INJECTED:", state["identity_failure_injected"])
print("TARGET CONTENT AFTER FAILURE:", actual)
print("EXPECTED ORIGINAL:", original)
print("EXPECTED REPLACEMENT:", replacement)

if (
    state["identity_failure_injected"]
    and caught is not None
    and actual == replacement
    and "rollback was incomplete" in caught.lower()
):
    print("RESULT: REPRODUCED — ROLLBACK REFUSED")
    sys.exit(0)

if actual == original:
    print("RESULT: ORIGINAL RESTORED")
    sys.exit(2)

print("RESULT: UNEXPECTED — REVIEW OUTPUT")
sys.exit(3)