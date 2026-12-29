import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage"
    r"\repair_patch_acl_lazy_v11_experimental.py"
)

spec = importlib.util.spec_from_file_location("v11_edge_test", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
CommittedError = module.AtomicReplaceCommittedError


def get_notes(exc):
    return getattr(exc, "__notes__", [])


def make_target(directory):
    target = Path(directory) / "target.bin"
    target.write_bytes(b"ORIGINAL")
    return target


def test_primary_keyboard_interrupt_and_cleanup_keyboard_interrupt():
    primary = KeyboardInterrupt("PRIMARY_INTERRUPT")
    cleanup = KeyboardInterrupt("CLEANUP_INTERRUPT")
    captured = []
    original_unlink = Path.unlink

    with tempfile.TemporaryDirectory() as directory:
        target = make_target(directory)

        def interrupted_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup
            return original_unlink(path, *args, **kwargs)

        try:
            with patch.object(
                module, "copy_owner_group_dacl",
                side_effect=primary
            ), patch.object(Path, "unlink", interrupted_unlink):
                try:
                    RepairPatch._atomic_replace(target, b"NEW")
                    raise AssertionError("Expected KeyboardInterrupt")
                except KeyboardInterrupt as caught:
                    assert caught is primary, "Primary interruption was replaced"

            assert target.read_bytes() == b"ORIGINAL"
            assert len(captured) == 1
            assert captured[0].exists(), "Expected interrupted temp cleanup"
            assert any(
                "Secondary temporary-file cleanup failure" in note
                for note in get_notes(primary)
            ), "Cleanup failure note missing from primary interruption"

            print("TEST 1: PASS")
        finally:
            for path in captured:
                path.unlink(missing_ok=True)


def test_primary_permission_error_and_cleanup_oserror():
    primary = PermissionError("PRIMARY_ACL_FAILURE")
    cleanup = OSError("CLEANUP_OSERROR")
    captured = []
    original_unlink = Path.unlink

    with tempfile.TemporaryDirectory() as directory:
        target = make_target(directory)

        def failed_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup
            return original_unlink(path, *args, **kwargs)

        try:
            with patch.object(
                module, "copy_owner_group_dacl",
                side_effect=primary
            ), patch.object(Path, "unlink", failed_unlink):
                try:
                    RepairPatch._atomic_replace(target, b"NEW")
                    raise AssertionError("Expected PermissionError")
                except PermissionError as caught:
                    assert caught is primary, "Primary error was replaced"

            assert target.read_bytes() == b"ORIGINAL"
            assert any(
                "Secondary temporary-file cleanup failure" in note
                for note in get_notes(primary)
            ), "Cleanup note missing from primary error"

            print("TEST 2: PASS")
        finally:
            for path in captured:
                path.unlink(missing_ok=True)


def test_committed_replace_with_two_interruptions():
    replace_interrupt = KeyboardInterrupt("REPLACE_INTERRUPT")
    cleanup_interrupt = KeyboardInterrupt("CLEANUP_INTERRUPT")
    captured = []
    real_replace = module.os.replace

    with tempfile.TemporaryDirectory() as directory:
        target = make_target(directory)

        def replace_then_interrupt(source, destination):
            real_replace(source, destination)
            raise replace_interrupt

        original_unlink = Path.unlink

        def interrupted_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup_interrupt
            return original_unlink(path, *args, **kwargs)

        with patch.object(
            module.os, "replace", replace_then_interrupt
        ), patch.object(
            Path, "unlink", interrupted_unlink
        ):
            try:
                RepairPatch._atomic_replace(target, b"NEW")
                raise AssertionError("Expected AtomicReplaceCommittedError")
            except CommittedError as caught:
                assert caught.original_exception is replace_interrupt
                assert caught.committed_identity is not None

        assert target.read_bytes() == b"NEW"
        assert len(captured) == 1
        assert not captured[0].exists(), "Replace should have moved temp file"
        assert any(
            "Secondary temporary-file cleanup failure" in note
            for note in get_notes(replace_interrupt)
        ), "Cleanup note missing from wrapped interruption"

        print("TEST 3: PASS")


tests = [
    test_primary_keyboard_interrupt_and_cleanup_keyboard_interrupt,
    test_primary_permission_error_and_cleanup_oserror,
    test_committed_replace_with_two_interruptions,
]

passed = 0

for test in tests:
    try:
        test()
        passed += 1
    except Exception as exc:
        print(f"FAIL: {test.__name__}: {type(exc).__name__}: {exc}")
        raise

print()
print(f"PASSED: {passed} / {len(tests)}")
print(f"FAILED: {len(tests) - passed}")
print("RESULT:", "ALL EDGE TESTS PASSED" if passed == len(tests) else "FAIL")
