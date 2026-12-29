import hashlib
import importlib.util
import tempfile
import traceback
from pathlib import Path

ROOT = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe")
CANDIDATE = ROOT / "repair_patch_acl_lazy_v20_candidate.py"

spec = importlib.util.spec_from_file_location(
    "repair_patch_v19_adversarial", CANDIDATE
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
PatchApplyError = module.PatchApplyError
OriginalHandleClass = module.OwnedCreateHandle

results = []


def environment():
    temp = tempfile.TemporaryDirectory(prefix="v19_adversarial_")
    workspace = Path(temp.name)
    project = workspace / "project"
    project.mkdir()
    return temp, project, RepairPatch(workspace)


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


def capture_handles():
    instances = []

    def factory(path):
        instance = OriginalHandleClass(path)
        instances.append(instance)
        return instance

    module.OwnedCreateHandle = factory
    return instances


def restore_handles(instances):
    module.OwnedCreateHandle = OriginalHandleClass
    for instance in instances:
        if instance.handle is not None:
            OriginalHandleClass.close(instance)


def expect_failure(repair, project, changes):
    try:
        repair.apply(
            project,
            make_patch(project, changes),
            lambda *args: None,
        )
    except BaseException as exc:
        return exc
    raise AssertionError("Expected apply() to fail")


def run_test(name, function):
    try:
        function()
        results.append((name, "PASS", ""))
        print(f"PASS: {name}")
    except BaseException as exc:
        results.append((name, "FAIL", repr(exc)))
        print(f"FAIL: {name}")
        print(f"  {type(exc).__name__}: {exc}")
        traceback.print_exc()


def test_identity_failure_before_registration():
    temp, project, repair = environment()
    instances = capture_handles()
    original_identity = OriginalHandleClass.identity

    def fail_identity(self):
        raise OSError("injected identity failure")

    OriginalHandleClass.identity = fail_identity

    try:
        error = expect_failure(
            repair,
            project,
            [create_change("orphan.txt", "payload")],
        )

        target = project / "orphan.txt"

        assert isinstance(error, PatchApplyError), (
            f"Expected PatchApplyError, got {type(error).__name__}: {error}"
        )
        assert "rollback was incomplete" in str(error).lower(), (
            f"Expected incomplete-rollback report, got: {error}"
        )
        assert len(instances) == 1, (
            f"Expected one owned handle, got {len(instances)}"
        )
        assert instances[0].handle is None, (
            "Owned handle was not closed after rollback failure"
        )
        assert target.exists(), (
            "Unverified created file should be preserved"
        )
        assert target.read_bytes() == b"", (
            "Unexpected content in preserved file"
        )

    finally:
        OriginalHandleClass.identity = original_identity
        restore_handles(instances)
        temp.cleanup()


def test_read_all_failure_preserves_created_file():
    temp, project, repair = environment()
    instances = capture_handles()
    original_read = OriginalHandleClass.read_all

    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)

    def fail_read(self):
        raise OSError("injected read_all failure")

    def fail_replace(target, data):
        raise OSError("injected later operation failure")

    OriginalHandleClass.read_all = fail_read
    repair._atomic_replace = fail_replace

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("created.txt", "new payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        target = project / "created.txt"
        assert isinstance(error, PatchApplyError)
        assert "rollback was incomplete" in str(error).lower()
        assert target.exists(), "Created file was unexpectedly deleted"
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        OriginalHandleClass.read_all = original_read
        restore_handles(instances)
        temp.cleanup()


def test_mark_delete_failure_preserves_created_file():
    temp, project, repair = environment()
    instances = capture_handles()
    original_mark = OriginalHandleClass.mark_delete

    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)

    def fail_mark(self):
        raise OSError("injected mark_delete failure")

    def fail_replace(target, data):
        raise OSError("injected later operation failure")

    OriginalHandleClass.mark_delete = fail_mark
    repair._atomic_replace = fail_replace

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("created.txt", "new payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        target = project / "created.txt"
        assert isinstance(error, PatchApplyError)
        assert "rollback was incomplete" in str(error).lower()
        assert target.exists(), "File was removed despite mark_delete failure"
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        OriginalHandleClass.mark_delete = original_mark
        restore_handles(instances)
        temp.cleanup()


def test_close_failure_during_rollback():
    temp, project, repair = environment()
    instances = capture_handles()
    original_close = OriginalHandleClass.close
    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)

    def fail_replace(target, data):
        raise OSError("injected later operation failure")

    repair._atomic_replace = fail_replace

    def fail_close_once(self):
        if not getattr(self, "_adversarial_close_failed", False):
            self._adversarial_close_failed = True
            raise OSError("injected rollback close failure")
        return original_close(self)

    OriginalHandleClass.close = fail_close_once

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("created.txt", "new payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        assert isinstance(error, PatchApplyError), (
            f"Unexpected exception type: {type(error).__name__}: {error!r}"
        )
        assert "rollback was incomplete" in str(error).lower(), (
            f"Unexpected rollback error message: {error!r}"
        )
        assert len(instances) == 1
        assert instances[0].handle is not None

    finally:
        OriginalHandleClass.close = original_close
        restore_handles(instances)
        temp.cleanup()

    assert not (project / "created.txt").exists(), (
        "File still exists after the retained handle was finally closed"
    )


def test_nested_directories_removed_after_rollback():
    temp, project, repair = environment()
    instances = capture_handles()
    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)

    def fail_replace(target, data):
        raise OSError("injected later operation failure")

    repair._atomic_replace = fail_replace

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("one/two/created.txt", "nested payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        assert isinstance(error, PatchApplyError)
        assert "rollback completed" in str(error).lower()
        assert not (project / "one").exists(), (
            "Empty directories created by transaction were not removed"
        )
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_handles(instances)
        temp.cleanup()


def test_foreign_file_in_created_directory_is_preserved():
    temp, project, repair = environment()
    instances = capture_handles()
    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)
    foreign_data = b"FOREIGN DATA - MUST SURVIVE"

    def fail_replace(target, data):
        foreign = project / "one" / "two" / "foreign.txt"
        foreign.write_bytes(foreign_data)
        raise OSError("injected later operation failure")

    repair._atomic_replace = fail_replace

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("one/two/created.txt", "nested payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        foreign = project / "one" / "two" / "foreign.txt"

        assert isinstance(error, PatchApplyError)
        assert "rollback was incomplete" in str(error).lower()
        assert foreign.exists(), "Foreign file was unexpectedly removed"
        assert foreign.read_bytes() == foreign_data
        assert not (project / "one" / "two" / "created.txt").exists()
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        restore_handles(instances)
        temp.cleanup()


def test_keyboard_interrupt_during_rollback():
    temp, project, repair = environment()
    instances = capture_handles()
    original_read = OriginalHandleClass.read_all
    existing = b"original replacement data"
    (project / "existing.txt").write_bytes(existing)

    def interrupt_read(self):
        raise KeyboardInterrupt("injected rollback interruption")

    def fail_replace(target, data):
        raise OSError("injected later operation failure")

    OriginalHandleClass.read_all = interrupt_read
    repair._atomic_replace = fail_replace

    try:
        error = expect_failure(
            repair,
            project,
            [
                create_change("created.txt", "new payload"),
                replace_change("existing.txt", existing, "replacement"),
            ],
        )

        assert isinstance(error, KeyboardInterrupt), (
            f"Expected KeyboardInterrupt, got {type(error).__name__}: {error!r}"
        )
        assert "injected rollback interruption" in str(error)

        assert (project / "created.txt").exists(), (
            "File disappeared despite interrupted rollback"
        )
        assert len(instances) == 1
        assert instances[0].handle is None

    finally:
        OriginalHandleClass.read_all = original_read
        restore_handles(instances)
        temp.cleanup()


print("V19 ADVERSARIAL CREATE-HANDLE TESTS")
print("Candidate:", CANDIDATE)
print("Python:", __import__("sys").version.split()[0])
print("Platform:", __import__("sys").platform)
print()

run_test(
    "identity failure before registration",
    test_identity_failure_before_registration,
)
run_test(
    "read_all failure preserves created file",
    test_read_all_failure_preserves_created_file,
)
run_test(
    "mark_delete failure preserves created file",
    test_mark_delete_failure_preserves_created_file,
)
run_test(
    "close failure during rollback",
    test_close_failure_during_rollback,
)
run_test(
    "nested directories removed after rollback",
    test_nested_directories_removed_after_rollback,
)
run_test(
    "foreign file in created directory is preserved",
    test_foreign_file_in_created_directory_is_preserved,
)
run_test(
    "KeyboardInterrupt during rollback",
    test_keyboard_interrupt_during_rollback,
)

print()
print("RESULT: {}/{} PASSED".format(
    sum(status == "PASS" for _, status, _ in results),
    len(results),
))

for name, status, detail in results:
    if status != "PASS":
        print(f"FAILED CASE: {name}")
        print(f"DETAIL: {detail}")

if any(status == "FAIL" for _, status, _ in results):
    raise SystemExit(1)

print("ALL ADVERSARIAL TESTS PASSED")
