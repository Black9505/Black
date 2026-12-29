import hashlib
import importlib.util
import sys
import uuid
from pathlib import Path

probe = Path(__file__).parent
module_path = probe / "repair_patch_acl_lazy_v4_localfree_experimental.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_precapture_test", module_path
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

workspace = probe / ("PreCaptureFailure_v4_" + uuid.uuid4().hex) / "workspace"
project = workspace / "ProjectProbe"
project.mkdir(parents=True, exist_ok=True)

target = project / "sample.txt"
original = "ORIGINAL-CONTENT"
target.write_text(original, encoding="utf-8")

real_identity = RepairPatch._file_identity
injected = {"done": False}

def fail_temp_identity(path):
    path = Path(path)
    if path.name.startswith(".black_repair_") and not injected["done"]:
        injected["done"] = True
        print("INJECTED FAILURE: temporary file identity capture")
        raise OSError("INJECTED_PRECAPTURE_FAILURE")
    return real_identity(path)

RepairPatch._file_identity = staticmethod(fail_temp_identity)

patch = {
    "version": 1,
    "project": "ProjectProbe",
    "changes": [{
        "path": "sample.txt",
        "action": "replace",
        "expected_sha256": hashlib.sha256(
            original.encode("utf-8")
        ).hexdigest(),
        "content": "REPLACEMENT-CONTENT",
    }],
}

error = None

try:
    engine = RepairPatch(workspace)
    engine.apply(
        project,
        patch,
        backup_callback=lambda *args: None,
    )
except Exception as exc:
    error = str(exc)
    print("EXPECTED ERROR:", error)

actual = target.read_text(encoding="utf-8")
temporary_files = list(project.glob(".black_repair_*.tmp"))

print("IDENTITY FAILURE INJECTED:", injected["done"])
print("TARGET CONTENT:", actual)
print("TEMPORARY FILES LEFT:", len(temporary_files))

passed = (
    injected["done"]
    and actual == original
    and len(temporary_files) == 0
    and error is not None
)

print(
    "RESULT:",
    "PASS — ORIGINAL PRESERVED, TEMP CLEANED"
    if passed else "FAIL — REVIEW REQUIRED"
)

sys.exit(0 if passed else 30)