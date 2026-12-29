import hashlib
import importlib.util
import os
import sys
import tempfile
import traceback
from pathlib import Path


BASE = Path(__file__).parent
MODULE_PATH = BASE / "repair_patch_acl_lazy_v20_candidate.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_v19_isolated_candidate",
    MODULE_PATH,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
PatchApplyError = module.PatchApplyError
PatchValidationError = module.PatchValidationError
OwnedCreateHandle = module.OwnedCreateHandle


def make_environment():
    temp = tempfile.TemporaryDirectory(prefix="v19_create_test_")
    workspace = Path(temp.name)
    project = workspace / "project"
    project.mkdir()
    repair = RepairPatch(workspace)
    return temp, workspace, project, repair


def make_patch(project, changes):
    return {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": changes,
    }


def create_change(path, content):
    return {
        "path": path,
        "action": "create",
        "expected_sha256": None,
        "content": content,
    }


def replace_change(path, original, replacement):
    return {
        "path": path,
        "action": "replace",
        "expected_sha256": hashlib.sha256(original).hexdigest(),
        "content": replacement,
    }


def install_capture():
    instances = []
    original_factory = module.OwnedCreateHandle

    def factory(path):
        instance = original_factory(path)
        instances.append(instance)
        return instance

    module.OwnedCreateHandle = factory
    return instances, original_factory


def restore_factory(original_factory):
    module.OwnedCreateHandle = original_factory


def test_successful_create():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()

    try:
        content = "V19 successful create\n"
        result = repair.apply(
            project,
            make_patch(project, [create_change("created.txt", content)]),
            lambda *args: None,
        )

        target = project / "created.txt"

        assert result["success"] is True, result
        assert result["files_changed"] == 1, result
        assert result["changed_paths"] == ["created.txt"], result
        assert target.read_bytes() == content.encode("utf-8")
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_factory(original_factory)
        temp.cleanup()


def test_partial_write_is_preserved():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()
    original_write = OwnedCreateHandle.write_all
    partial = b"PARTIAL-V19"

    def fail_after_partial(self, data):
        original_write(self, partial)
        raise OSError("injected partial write failure")

    OwnedCreateHandle.write_all = fail_after_partial

    try:
        try:
            repair.apply(
                project,
                make_patch(
                    project,
                    [create_change("partial.txt", "complete content")],
                ),
                lambda *args: None,
            )
            raise AssertionError("Expected PatchApplyError")

        except PatchApplyError as exc:
            assert "rollback was incomplete" in str(exc).lower(), str(exc)
            assert "partial content was preserved" in str(exc).lower(), str(exc)

        target = project / "partial.txt"
        assert target.exists(), "Partial file was unexpectedly deleted"
        assert target.read_bytes() == partial
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        OwnedCreateHandle.write_all = original_write
        restore_factory(original_factory)
        temp.cleanup()


def test_later_failure_rolls_back_created_file():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()

    original_data = b"original replacement target\n"
    (project / "existing.txt").write_bytes(original_data)

    def fail_replace(target, data):
        raise OSError("injected second-operation failure")

    repair._atomic_replace = fail_replace

    try:
        patch = make_patch(
            project,
            [
                create_change("new.txt", "new content"),
                replace_change("existing.txt", original_data, "replacement"),
            ],
        )

        try:
            repair.apply(project, patch, lambda *args: None)
            raise AssertionError("Expected PatchApplyError")
        except PatchApplyError as exc:
            assert "rollback completed" in str(exc).lower(), str(exc)

        assert not (project / "new.txt").exists(), (
            "Created file remained after successful rollback"
        )
        assert (project / "existing.txt").read_bytes() == original_data
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_factory(original_factory)
        temp.cleanup()


def test_external_path_operations_are_blocked():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()

    created_path = project / "locked.txt"
    source_path = project / "replacement_source.txt"
    source_path.write_bytes(b"external replacement source")

    blocked = {
        "write": False,
        "unlink": False,
        "replace": False,
    }

    def fail_replace(target, data):
        try:
            created_path.write_bytes(b"external overwrite")
        except OSError:
            blocked["write"] = True

        try:
            created_path.unlink()
        except OSError:
            blocked["unlink"] = True

        try:
            os.replace(source_path, created_path)
        except OSError:
            blocked["replace"] = True

        raise OSError("injected failure after external access attempts")

    repair._atomic_replace = fail_replace

    try:
        patch = make_patch(
            project,
            [
                create_change("locked.txt", "owned content"),
                replace_change(
                    "existing.txt",
                    b"original",
                    "replacement",
                ),
            ],
        )

        (project / "existing.txt").write_bytes(b"original")

        try:
            repair.apply(project, patch, lambda *args: None)
            raise AssertionError("Expected PatchApplyError")
        except PatchApplyError:
            pass

        assert all(blocked.values()), (
            f"Some external path operation was not blocked: {blocked}"
        )
        assert not created_path.exists(), (
            "Owned file was not deleted during rollback"
        )
        assert source_path.read_bytes() == b"external replacement source"
        assert (project / "existing.txt").read_bytes() == b"original"
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_factory(original_factory)
        temp.cleanup()


def test_changed_content_is_preserved():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()

    original_content = b"original created content"

    def tamper_then_fail(target, data):
        assert len(instances) == 1
        instances[0].write_all(b"-external-change")
        raise OSError("injected failure after content modification")

    repair._atomic_replace = tamper_then_fail

    try:
        patch = make_patch(
            project,
            [
                create_change("tampered.txt", original_content.decode()),
                replace_change("existing.txt", b"before", "after"),
            ],
        )
        (project / "existing.txt").write_bytes(b"before")

        try:
            repair.apply(project, patch, lambda *args: None)
            raise AssertionError("Expected PatchApplyError")
        except PatchApplyError as exc:
            assert "rollback was incomplete" in str(exc).lower(), str(exc)
            assert "content changed" in str(exc).lower(), str(exc)

        target = project / "tampered.txt"
        assert target.exists(), "Changed file was unexpectedly deleted"
        assert target.read_bytes() == original_content + b"-external-change"
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_factory(original_factory)
        temp.cleanup()


def test_post_commit_close_failure_reports_committed():
    temp, workspace, project, repair = make_environment()
    instances, original_factory = install_capture()
    original_close = OwnedCreateHandle.close

    def fail_close_once(self):
        if not getattr(self, "_test_close_failed", False):
            self._test_close_failed = True
            raise OSError("injected CloseHandle failure")
        return original_close(self)

    OwnedCreateHandle.close = fail_close_once

    try:
        content = b"committed content"

        try:
            repair.apply(
                project,
                make_patch(
                    project,
                    [create_change("committed.txt", content.decode())],
                ),
                lambda *args: None,
            )
            raise AssertionError("Expected committed PatchApplyError")

        except PatchApplyError as exc:
            assert getattr(exc, "committed", False) is True, (
                "Committed flag was not set"
            )
            assert "no rollback was attempted" in str(exc).lower(), str(exc)

        target = project / "committed.txt"

        assert target.exists()
        assert len(instances) == 1
        assert instances[0].handle is not None

        # Exclusive handle intentionally blocks pathname-based reads.
        # Verify the committed bytes through the owned handle itself.
        assert instances[0].read_all() == content

    finally:
        OwnedCreateHandle.close = original_close

        # Always release the retained handle before deleting the temp tree.
        for instance in instances:
            if instance.handle is not None:
                original_close(instance)

        restore_factory(original_factory)
        temp.cleanup()


def test_existing_destination_is_never_overwritten():
    temp, workspace, project, repair = make_environment()
    existing = project / "already.txt"
    existing.write_bytes(b"keep original")

    try:
        try:
            repair.apply(
                project,
                make_patch(
                    project,
                    [create_change("already.txt", "must not overwrite")],
                ),
                lambda *args: None,
            )
            raise AssertionError("Expected PatchValidationError")

        except PatchValidationError:
            pass

        assert existing.read_bytes() == b"keep original"

    finally:
        temp.cleanup()


TESTS = [
    test_successful_create,
    test_partial_write_is_preserved,
    test_later_failure_rolls_back_created_file,
    test_external_path_operations_are_blocked,
    test_changed_content_is_preserved,
    test_post_commit_close_failure_reports_committed,
    test_existing_destination_is_never_overwritten,
]


def main():
    print("V19 ISOLATED BEHAVIORAL TESTS")
    print("Candidate:", MODULE_PATH)
    print("Python:", sys.version.split()[0])
    print("Platform:", os.name)
    print()

    if os.name != "nt":
        raise RuntimeError("These tests require Windows")

    failures = []

    for test in TESTS:
        try:
            test()
            print("PASS:", test.__name__)
        except BaseException as exc:
            failures.append((test.__name__, exc))
            print("FAIL:", test.__name__)
            print(" ", type(exc).__name__ + ":", exc)
            traceback.print_exc()

    print()
    print(f"RESULT: {len(TESTS) - len(failures)}/{len(TESTS)} PASSED")

    if failures:
        for name, exc in failures:
            print("FAILED:", name, repr(exc))
        raise SystemExit(1)

    print("ALL V19 BEHAVIORAL TESTS PASSED")


if __name__ == "__main__":
    main()
