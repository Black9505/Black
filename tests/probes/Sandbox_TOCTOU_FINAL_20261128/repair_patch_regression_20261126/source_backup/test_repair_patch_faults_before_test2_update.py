import os
import sys
import json
import builtins
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent / "package_src"
sys.path.insert(0, str(ROOT / "core"))

from auto_repair import AutoRepairManager
from repair_patch import RepairPatch, PatchApplyError


def test_manifest_hardlink_race():
    print("\n[TEST 1] Pre-existing hardlink at legacy temporary path")

    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        folder = Path(tmp)
        session = folder / "session"
        session.mkdir()

        outside = folder / "outside.txt"
        outside.write_text("DO_NOT_MODIFY", encoding="utf-8")

        legacy_temporary = session / "manifest.json.tmp"
        os.link(outside, legacy_temporary)

        manager = AutoRepairManager.__new__(AutoRepairManager)

        manager._write_manifest(
            session,
            {
                "format": 1,
                "project": "RaceTest",
                "created_at": "2026-11-26T20:00:00+03:00",
                "changes": [{"path": "main.py"}],
            },
        )

        unchanged = outside.read_text(encoding="utf-8")
        manifest = json.loads(
            (session / "manifest.json").read_text(encoding="utf-8")
        )

        if unchanged != "DO_NOT_MODIFY":
            raise AssertionError("External hardlink target was modified.")

        if manifest.get("project") != "RaceTest":
            raise AssertionError("Manifest content is incorrect.")

        if not legacy_temporary.exists():
            raise AssertionError("Legacy hardlink path was unexpectedly removed.")

        print("VULNERABILITY BLOCKED")
        print("External hardlink target unchanged.")
        print("Manifest created and validated.")
        print("Pre-existing legacy hardlink left untouched.")

def test_identity_failure_after_replace():
    print("\n[TEST 2] Identity failure after atomic replacement")

    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        workspace = Path(tmp) / "workspace"
        project = workspace / "FaultTest"
        project.mkdir(parents=True)

        target = project / "main.py"
        original = "print('ORIGINAL')\n"
        replacement = "print('REPLACED')\n"
        target.write_bytes(original.encode("utf-8"))

        repair = RepairPatch(workspace)
        state = {"replaced": False, "failed": False}

        original_atomic = repair._atomic_replace
        original_identity = repair._file_identity

        def atomic_wrapper(path, data):
            original_atomic(path, data)
            state["replaced"] = True

        def identity_wrapper(path):
            if state["replaced"] and not state["failed"]:
                state["failed"] = True
                raise OSError("Injected identity lookup failure")
            return original_identity(path)

        repair._atomic_replace = atomic_wrapper
        repair._file_identity = identity_wrapper

        import hashlib

        patch_data = {
            "version": RepairPatch.VERSION,
            "project": project.name,
            "changes": [{
                "path": "main.py",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    original.encode("utf-8")
                ).hexdigest(),
                "content": replacement,
            }],
        }

        try:
            repair.apply(
                project,
                patch_data,
                backup_callback=lambda *args, **kwargs: None,
            )
            print("NOT REPRODUCED: apply returned successfully")

        except PatchApplyError as exc:
            current = target.read_text(encoding="utf-8")

            if "CRITICAL" in str(exc) and current == replacement:
                print("VULNERABILITY REPRODUCED")
                print("Rollback did not restore the original file.")
            else:
                print("Different failure:", str(exc))
                print("Current file:", repr(current))


if __name__ == "__main__":
    test_manifest_hardlink_race()
    test_identity_failure_after_replace()