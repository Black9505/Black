import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

module_path = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\V12RegressionStage"
    r"\repair_patch_acl_lazy_v11_experimental.py"
)

spec = importlib.util.spec_from_file_location("v11_chain_audit", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch
CommittedError = module.AtomicReplaceCommittedError


def notes(exc):
    return getattr(exc, "__notes__", [])


def temp_target(directory):
    target = Path(directory) / "target.bin"
    target.write_bytes(b"ORIGINAL")
    return target


def test_cleanup_interruption_chains_from_primary_error():
    primary = PermissionError("PRIMARY_ACL_ERROR")
    cleanup = KeyboardInterrupt("CLEANUP_INTERRUPT")
    captured = []
    real_unlink = Path.unlink

    with tempfile.TemporaryDirectory() as directory:
        target = temp_target(directory)

        def interrupted_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup
            return real_unlink(path, *args, **kwargs)

        try:
            with patch.object(
                module,
                "copy_owner_group_dacl",
                side_effect=primary,
            ), patch.object(
                Path,
                "unlink",
                interrupted_unlink,
            ):
                try:
                    RepairPatch._atomic_replace(target, b"NEW")
                    raise AssertionError("Expected cleanup interruption")
                except KeyboardInterrupt as caught:
                    assert caught is cleanup
                    assert caught.__cause__ is primary
                    assert any(
                        "Primary operation also failed" in note
                        for note in notes(caught)
                    )

            assert target.read_bytes() == b"ORIGINAL"
            print("TEST 1: PASS — cleanup interruption chains from primary")

        finally:
            for path in captured:
                real_unlink(path, missing_ok=True)


def test_primary_interruption_keeps_cleanup_note():
    primary = KeyboardInterrupt("PRIMARY_INTERRUPT")
    cleanup = KeyboardInterrupt("CLEANUP_INTERRUPT")
    captured = []
    real_unlink = Path.unlink

    with tempfile.TemporaryDirectory() as directory:
        target = temp_target(directory)

        def interrupted_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup
            return real_unlink(path, *args, **kwargs)

        try:
            with patch.object(
                module,
                "copy_owner_group_dacl",
                side_effect=primary,
            ), patch.object(
                Path,
                "unlink",
                interrupted_unlink,
            ):
                try:
                    RepairPatch._atomic_replace(target, b"NEW")
                    raise AssertionError("Expected primary interruption")
                except KeyboardInterrupt as caught:
                    assert caught is primary
                    assert any(
                        "Secondary temporary-file cleanup failure" in note
                        for note in notes(caught)
                    )

            assert target.read_bytes() == b"ORIGINAL"
            print("TEST 2: PASS — primary interruption retained with cleanup note")

        finally:
            for path in captured:
                real_unlink(path, missing_ok=True)


def test_committed_error_preserves_cause_and_original_notes():
    replace_interrupt = KeyboardInterrupt("REPLACE_INTERRUPT")
    cleanup_interrupt = KeyboardInterrupt("CLEANUP_INTERRUPT")
    captured = []
    real_replace = module.os.replace
    real_unlink = Path.unlink

    with tempfile.TemporaryDirectory() as directory:
        target = temp_target(directory)

        def replace_then_interrupt(source, destination):
            real_replace(source, destination)
            raise replace_interrupt

        def interrupted_unlink(path, *args, **kwargs):
            if path.name.startswith(".black_repair_"):
                captured.append(path)
                raise cleanup_interrupt
            return real_unlink(path, *args, **kwargs)

        with patch.object(
            module.os,
            "replace",
            replace_then_interrupt,
        ), patch.object(
            Path,
            "unlink",
            interrupted_unlink,
        ):
            try:
                RepairPatch._atomic_replace(target, b"NEW")
                raise AssertionError("Expected committed error")
            except CommittedError as caught:
                assert caught.original_exception is replace_interrupt
                assert caught.__cause__ is replace_interrupt
                assert caught.committed_identity is not None

        assert target.read_bytes() == b"NEW"
        assert any(
            "Secondary temporary-file cleanup failure" in note
            for note in notes(replace_interrupt)
        )

        print("TEST 3: PASS — committed error preserves cause and original notes")


tests = [
    test_cleanup_interruption_chains_from_primary_error,
    test_primary_interruption_keeps_cleanup_note,
    test_committed_error_preserves_cause_and_original_notes,
]

passed = 0

for test in tests:
    test()
    passed += 1

print()
print(f"PASSED: {passed} / {len(tests)}")
print(f"FAILED: {len(tests) - passed}")
print("RESULT:", "ALL EXCEPTION CHAIN TESTS PASSED" if passed == len(tests) else "FAIL")
