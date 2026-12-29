import importlib.util
import os
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v15_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "repair_patch_v15_unlink_toctou_probe",
    MODULE_PATH,
)
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load V15 candidate")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
PatchApplyError = module.PatchApplyError

BACKUP_CALLBACK = lambda relative_path, target_path, original_bytes: None

def make_patch():
    return {
        "version": 1,
        "project": "project",
        "changes": [
            {
                "path": "owned.txt",
                "action": "create",
                "expected_sha256": None,
                "content": "ORIGINAL PATCH CONTENT",
            },
            {
                "path": "second.txt",
                "action": "create",
                "expected_sha256": None,
                "content": "SECOND FILE",
            },
        ],
    }

def run_probe(mode):
    with tempfile.TemporaryDirectory(prefix=f"v15_unlink_{mode}_") as temp:
        workspace = Path(temp)
        project = workspace / "project"
        project.mkdir()

        engine = RepairPatch(workspace)
        original_create = engine._create_exclusive
        create_calls = {"count": 0}

        target = project / "owned.txt"
        external_bytes = b"EXTERNAL DATA WRITTEN AFTER V15 VERIFICATION"
        external_path = project / "attacker_replacement.tmp"

        def injected_create(path, data, on_created):
            create_calls["count"] += 1
            if create_calls["count"] == 1:
                return original_create(path, data, on_created)
            raise OSError("INJECTED FAILURE: trigger rollback")

        engine._create_exclusive = injected_create

        original_unlink = Path.unlink
        interception = {"triggered": False}
        observations = {}

        def intercepted_unlink(self, *args, **kwargs):
            if self == target and not interception["triggered"]:
                interception["triggered"] = True

                observations["exists_before_attack"] = target.is_file()
                observations["bytes_before_attack"] = target.read_bytes()

                if mode == "in_place":
                    with target.open("wb") as stream:
                        stream.write(external_bytes)
                        stream.flush()
                        os.fsync(stream.fileno())
                elif mode == "replace":
                    external_path.write_bytes(external_bytes)
                    os.replace(external_path, target)
                else:
                    raise AssertionError(f"Unknown mode: {mode}")

                observations["bytes_after_attack"] = target.read_bytes()

            return original_unlink(self, *args, **kwargs)

        Path.unlink = intercepted_unlink
        caught = None

        try:
            try:
                engine.apply(project, make_patch(), BACKUP_CALLBACK)
            except PatchApplyError as exc:
                caught = exc
        finally:
            Path.unlink = original_unlink

        observations["interception_triggered"] = interception["triggered"]
        observations["target_exists_after_apply"] = target.exists()
        observations["external_data_deleted"] = (
            interception["triggered"] and not target.exists()
        )
        observations["apply_exception"] = repr(caught)

        print(f"\n=== TOCTOU PROBE: {mode.upper()} ===")
        for key, value in observations.items():
            print(f"{key}: {value}")

        if not interception["triggered"]:
            raise AssertionError("Rollback unlink interception did not trigger")

        if not observations["external_data_deleted"]:
            print("RESULT: External data survived; inspect behavior.")
        else:
            print("CONFIRMED: V15 unlinked the target after external modification.")

run_probe("in_place")
run_probe("replace")

print("\nPROBE COMPLETE")
