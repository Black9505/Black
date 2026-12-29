import hashlib
import importlib.util
import os
import tempfile
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\repair_patch_acl_lazy_v15_candidate.py"
)

spec = importlib.util.spec_from_file_location(
    "repair_patch_v15_created_rollback_test",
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


def make_engine(temp_root):
    workspace = Path(temp_root)
    project = workspace / "project"
    project.mkdir()
    return RepairPatch(workspace), project


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def test_external_in_place_modification_is_preserved():
    with tempfile.TemporaryDirectory(prefix="v15_external_modify_") as temp:
        engine, project = make_engine(temp)
        original_create = engine._create_exclusive
        calls = {"count": 0}
        external_bytes = b"EXTERNAL MODIFICATION - MUST NOT BE DELETED"

        def injected_create(target, data, on_created):
            calls["count"] += 1

            if calls["count"] == 1:
                original_create(target, data, on_created)

                with target.open("r+b") as stream:
                    stream.seek(0)
                    stream.write(external_bytes)
                    stream.truncate()
                    stream.flush()
                    os.fsync(stream.fileno())

                return

            raise OSError("INJECTED FAILURE: second file creation")

        engine._create_exclusive = injected_create

        caught = None
        try:
            engine.apply(project, make_patch(), BACKUP_CALLBACK)
        except PatchApplyError as exc:
            caught = exc

        target = project / "owned.txt"

        require(caught is not None, "Expected PatchApplyError")
        require(target.is_file(), "Externally modified file was deleted")
        require(
            target.read_bytes() == external_bytes,
            "External content was not preserved",
        )
        require(
            "externally" in str(caught).lower()
            or "incomplete" in str(caught).lower(),
            "Expected rollback refusal to be reported",
        )

        print("TEST 1: PASS - external in-place modification preserved")
        print("  File exists:", target.exists())
        print("  External bytes preserved:", target.read_bytes() == external_bytes)
        print("  Exception:", repr(caught))


def test_unchanged_created_file_is_removed():
    with tempfile.TemporaryDirectory(prefix="v15_normal_rollback_") as temp:
        engine, project = make_engine(temp)
        original_create = engine._create_exclusive
        calls = {"count": 0}

        def injected_create(target, data, on_created):
            calls["count"] += 1

            if calls["count"] == 1:
                return original_create(target, data, on_created)

            raise OSError("INJECTED FAILURE: second file creation")

        engine._create_exclusive = injected_create

        caught = None
        try:
            engine.apply(project, make_patch(), BACKUP_CALLBACK)
        except PatchApplyError as exc:
            caught = exc

        target = project / "owned.txt"

        require(caught is not None, "Expected PatchApplyError")
        require(
            not target.exists(),
            "Unmodified file was not removed during rollback",
        )

        print("TEST 2: PASS - unchanged created file removed")
        print("  File exists after rollback:", target.exists())
        print("  Exception:", repr(caught))


def test_partial_created_file_is_not_deleted():
    with tempfile.TemporaryDirectory(prefix="v15_partial_write_") as temp:
        engine, project = make_engine(temp)
        calls = {"count": 0}
        partial_bytes = b"PARTIAL WRITE - KEEP THIS FILE"

        def injected_create(target, data, on_created):
            calls["count"] += 1

            if calls["count"] != 1:
                raise OSError("Unexpected second create call")

            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
            if hasattr(os, "O_BINARY"):
                flags |= os.O_BINARY

            fd = os.open(target, flags, 0o600)

            try:
                identity_stat = os.fstat(fd)
                identity = (
                    int(identity_stat.st_dev),
                    int(identity_stat.st_ino),
                )

                on_created(identity)

                written = os.write(fd, partial_bytes)
                require(
                    written == len(partial_bytes),
                    "Could not write the complete partial-test payload",
                )

            finally:
                os.close(fd)

            raise OSError("INJECTED FAILURE: interrupted partial creation")

        engine._create_exclusive = injected_create

        caught = None
        try:
            engine.apply(project, make_patch(), BACKUP_CALLBACK)
        except PatchApplyError as exc:
            caught = exc

        target = project / "owned.txt"

        require(caught is not None, "Expected PatchApplyError")
        require(
            target.is_file(),
            "Partial file was deleted despite unverified completion",
        )
        require(
            target.read_bytes() == partial_bytes,
            "Partial file content was not preserved",
        )
        require(
            "not fully committed" in str(caught).lower()
            or "incomplete" in str(caught).lower(),
            "Expected incomplete-file rollback refusal",
        )

        print("TEST 3: PASS - partial created file preserved")
        print("  File exists:", target.exists())
        print("  Partial bytes preserved:", target.read_bytes() == partial_bytes)
        print("  Exception:", repr(caught))


tests = [
    test_external_in_place_modification_is_preserved,
    test_unchanged_created_file_is_removed,
    test_partial_created_file_is_not_deleted,
]

failures = []

for test in tests:
    try:
        test()
    except BaseException as exc:
        failures.append((test.__name__, exc))
        print("FAIL:", test.__name__, repr(exc))

print()
print("========== V15 TEST SUMMARY ==========")
print("Passed:", len(tests) - len(failures))
print("Failed:", len(failures))

if failures:
    for name, exc in failures:
        print("FAILURE DETAIL:", name, repr(exc))
    raise SystemExit(1)

print("ALL 3 V15 TESTS PASSED")
