import hashlib
import importlib.util
import sys
import uuid
from pathlib import Path

probe = Path(__file__).parent
module_path = probe / "repair_patch_acl_lazy_v4_localfree_experimental.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_rollback_identity", module_path
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

workspace = probe / ("RollbackIdentity_v4_" + uuid.uuid4().hex) / "workspace"
project = workspace / "ProjectProbe"
project.mkdir(parents=True, exist_ok=True)

target = project / "sample.txt"
original = "ORIGINAL-CONTENT"
replacement = "REPLACEMENT-CONTENT"
target.write_text(original, encoding="utf-8")

captured = []
real_atomic = RepairPatch._atomic_replace

def recording_atomic(path, data):
    identity = real_atomic(path, data)
    captured.append((data, identity))
    print("ATOMIC REPLACE RETURNED:", identity)
    return identity

RepairPatch._atomic_replace = staticmethod(recording_atomic)

def fail_second_create(*args, **kwargs):
    raise OSError("INJECTED_FAILURE")

RepairPatch._create_exclusive = staticmethod(fail_second_create)

patch = {
    "version": 1,
    "project": "ProjectProbe",
    "changes": [
        {
            "path": "sample.txt",
            "action": "replace",
            "expected_sha256": hashlib.sha256(
                original.encode("utf-8")
            ).hexdigest(),
            "content": replacement,
        },
        {
            "path": "second.txt",
            "action": "create",
            "expected_sha256": None,
            "content": "SECOND",
        },
    ],
}

try:
    RepairPatch(workspace).apply(
        project,
        patch,
        backup_callback=lambda *args: None,
    )
except Exception as exc:
    print("EXPECTED APPLY ERROR:", exc)

actual = target.read_text(encoding="utf-8")
actual_identity = RepairPatch._file_identity(target)

print("ATOMIC CALL COUNT:", len(captured))
print("RESTORED CONTENT:", actual)
print("LAST RETURNED IDENTITY:", captured[-1][1] if captured else None)
print("ACTUAL RESTORED IDENTITY:", actual_identity)

passed = (
    len(captured) == 2
    and captured[0][0] == replacement.encode("utf-8")
    and captured[1][0] == original.encode("utf-8")
    and captured[1][1] == actual_identity
    and actual == original
)

print("RESULT:", "PASS" if passed else "FAIL")
sys.exit(0 if passed else 40)