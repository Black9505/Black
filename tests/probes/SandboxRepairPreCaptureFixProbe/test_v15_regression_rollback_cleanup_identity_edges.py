import hashlib
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

SANDBOX = Path(
    r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe"
)
MODULE_PATH = SANDBOX / "repair_patch_acl_lazy_v15_candidate.py"

spec = importlib.util.spec_from_file_location(
    "v14_rollback_cleanup_identity_edges",
    MODULE_PATH,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

def make_patch(project, original, replacement):
    return {
        "version": RepairPatch.VERSION,
        "project": project.name,
        "changes": [{
            "path": "target.txt",
            "action": "replace",
            "expected_sha256": hashlib.sha256(original).hexdigest(),
            "content": replacement.decode("utf-8"),
        }],
    }


def run_case(mode):
    with tempfile.TemporaryDirectory(
        prefix=f"v14_edge_{mode}_"
    ) as temp:
        workspace = Path(temp)
        project = workspace / "project"
        project.mkdir()

        target = project / "target.txt"

        original = b"ORIGINAL-CONTENT"
        replacement = b"REPLACEMENT-CONTENT"

        target.write_bytes(original)

        real_replace = module.os.replace
        real_snapshot = RepairPatch._file_snapshot
        real_identity = RepairPatch._file_identity
        real_unlink = Path.unlink

        replace_calls = []
        replace_attempted = False
        snapshot_interrupted = False
        unlink_interrupted = False
        identity_swapped = False
        prepared_identity = None
        external_identity = None
        leftover_temp = None

        primary_interrupt = KeyboardInterrupt(
            f"PRIMARY_INTERRUPT_{mode}"
        )

        rollback_interrupt = KeyboardInterrupt(
            "SECONDARY_ROLLBACK_INTERRUPT"
        )

        def injected_replace(source, destination):
            nonlocal replace_attempted, prepared_identity

            source = Path(source)
            destination = Path(destination)

            replace_calls.append((source, destination))
            replace_attempted = True

            if len(replace_calls) == 1:
                if mode == "cleanup":
                    raise OSError("INITIAL_REPLACE_FAILURE")

                prepared_stat = source.stat()
                prepared_identity = (
                    prepared_stat.st_dev,
                    prepared_stat.st_ino,
                )

                real_replace(source, destination)

                if mode == "rollback_interrupt":
                    raise OSError("POST_COMMIT_REPLACE_ERROR")

                if mode == "identity_conflict":
                    raise OSError("POST_COMMIT_REPLACE_ERROR")

            if mode == "rollback_interrupt" and len(replace_calls) == 2:
                raise rollback_interrupt

            return real_replace(source, destination)

        def injected_snapshot(path):
            nonlocal snapshot_interrupted

            path = Path(path)

            if (
                replace_attempted
                and path == target
                and not snapshot_interrupted
            ):
                snapshot_interrupted = True
                raise primary_interrupt

            return real_snapshot(path)

        def injected_unlink(path, missing_ok=False):
            nonlocal unlink_interrupted, leftover_temp

            path = Path(path)

            if (
                mode == "cleanup"
                and path.name.startswith(".black_repair_")
                and not unlink_interrupted
            ):
                unlink_interrupted = True
                leftover_temp = path
                raise OSError("INJECTED_TEMPORARY_CLEANUP_FAILURE")

            return real_unlink(path, missing_ok=missing_ok)

        def injected_identity(path):
            nonlocal identity_swapped, external_identity

            path = Path(path)

            if (
                mode == "identity_conflict"
                and snapshot_interrupted
                and path == target
                and not identity_swapped
            ):
                identity_swapped = True

                external = target.with_name(
                    ".external_identity_replacement"
                )
                external.write_bytes(replacement)

                real_replace(external, target)

                stat_result = target.stat()
                external_identity = (
                    stat_result.st_dev,
                    stat_result.st_ino,
                )

                print(
                    "EXTERNAL FILE SWAP: performed immediately "
                    "before rollback identity check"
                )

            return real_identity(path)

        repair = RepairPatch(workspace)
        caught_primary = False

        patches = [
            patch.object(
                module,
                "copy_owner_group_dacl",
                lambda source, destination: None,
            ),
            patch.object(
                module.os,
                "replace",
                injected_replace,
            ),
            patch.object(
                RepairPatch,
                "_file_snapshot",
                staticmethod(injected_snapshot),
            ),
        ]

        if mode == "cleanup":
            patches.append(
                patch.object(Path, "unlink", injected_unlink)
            )

        if mode == "identity_conflict":
            patches.append(
                patch.object(
                    RepairPatch,
                    "_file_identity",
                    staticmethod(injected_identity),
                )
            )

        from contextlib import ExitStack

        with ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)

            try:
                repair.apply(
                    project,
                    make_patch(project, original, replacement),
                    lambda *args: None,
                )
                raise AssertionError("Expected primary KeyboardInterrupt")

            except KeyboardInterrupt as caught:
                caught_primary = caught is primary_interrupt

        actual = target.read_bytes()
        notes = getattr(primary_interrupt, "__notes__", [])

        incomplete = any(
            "rollback was incomplete" in note.lower()
            for note in notes
        )
        refusal = any(
            "refusing unsafe rollback" in note.lower()
            or "refusing unsafe" in note.lower()
            for note in notes
        )
        cleanup_note = any(
            "secondary temporary-file cleanup failure" in note.lower()
            for note in notes
        )

        print(f"\n=== V14 EDGE CASE: {mode.upper()} ===")
        print("REPLACE CALLS:", len(replace_calls))
        print("PRIMARY INTERRUPT PRESERVED:", caught_primary)
        print("SNAPSHOT INTERRUPTED:", snapshot_interrupted)
        print("TARGET IS ORIGINAL:", actual == original)
        print("TARGET IS REPLACEMENT:", actual == replacement)
        print("ROLLBACK INCOMPLETE REPORTED:", incomplete)
        print("UNSAFE ROLLBACK REFUSED:", refusal)
        print("CLEANUP FAILURE RECORDED:", cleanup_note)

        if mode == "rollback_interrupt":
            print(
                "SECONDARY INTERRUPT INJECTED:",
                len(replace_calls) == 2,
            )
            print(
                "SECONDARY INTERRUPT IDENTIFIABLE:",
                any(
                    "SECONDARY_ROLLBACK_INTERRUPT" in note
                    for note in notes
                ),
            )

            assert caught_primary
            assert snapshot_interrupted
            assert len(replace_calls) == 2
            assert actual == replacement
            assert incomplete
            assert not refusal

        elif mode == "cleanup":
            print("TEMPORARY FILE LEFT BY INJECTION:", leftover_temp)
            print(
                "TEMPORARY FILE EXISTS:",
                leftover_temp is not None and leftover_temp.exists(),
            )

            assert caught_primary
            assert snapshot_interrupted
            assert len(replace_calls) == 1
            assert actual == original
            assert cleanup_note
            assert not incomplete
            assert leftover_temp is not None
            assert leftover_temp.exists()

            # Remove the deliberately stranded temporary file
            # after leaving the fault-injection context.
            real_unlink(leftover_temp, missing_ok=True)

            assert not leftover_temp.exists()
            print("TEST TEMPORARY FILE CLEANED AFTER TEST: True")

        elif mode == "identity_conflict":
            print("IDENTITY SWAP INJECTED:", identity_swapped)
            print("PREPARED IDENTITY:", prepared_identity)
            print("EXTERNAL IDENTITY:", external_identity)
            print(
                "IDENTITIES DIFFER:",
                prepared_identity != external_identity,
            )

            assert caught_primary
            assert snapshot_interrupted
            assert identity_swapped
            assert prepared_identity != external_identity
            assert len(replace_calls) == 1
            assert actual == replacement
            assert incomplete
            assert refusal

        for note in notes:
            print("NOTE:", note)

        print("CASE RESULT: PASS")


protected = [
    Path(r"D:\BLACK_AI_DEV_TEAM\app\core\repair_patch.py"),
    SANDBOX / "repair_patch_acl_lazy_v12_experimental.py",
    SANDBOX / "repair_patch_acl_lazy_v13_candidate.py",
    MODULE_PATH,
]

before = {
    path: hashlib.sha256(path.read_bytes()).hexdigest()
    for path in protected
}

run_case("rollback_interrupt")
run_case("cleanup")
run_case("identity_conflict")

after = {
    path: hashlib.sha256(path.read_bytes()).hexdigest()
    for path in protected
}

assert before == after, "Protected source file changed"

print("\n=== PROTECTED SOURCE INTEGRITY ===")
for path, digest in after.items():
    print(path.name, digest)

print("\nALL V14 EDGE TESTS PASSED: 3/3")
print("PRODUCTION, V12, V13 AND V14 SOURCE UNCHANGED")
