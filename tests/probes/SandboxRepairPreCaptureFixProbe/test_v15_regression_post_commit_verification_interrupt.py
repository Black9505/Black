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
    "v14_post_commit_interrupt_probe", MODULE_PATH
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

RepairPatch = module.RepairPatch

def run_case(mode):
    with tempfile.TemporaryDirectory(prefix=f"v14_{mode}_") as temp:
        workspace = Path(temp)
        project = workspace / "project"
        project.mkdir()

        target = project / "target.txt"
        original = b"ORIGINAL-CONTENT"
        replacement = b"REPLACEMENT-CONTENT"
        external = b"EXTERNAL-CHANGE"
        target.write_bytes(original)

        real_replace = module.os.replace
        real_snapshot = RepairPatch._file_snapshot

        replace_calls = []
        replace_attempted = False
        committed = False
        snapshot_interrupt_injected = False

        primary_interrupt = KeyboardInterrupt(
            f"POST_COMMIT_SNAPSHOT_INTERRUPTED_{mode}"
        )

        def injected_replace(source, destination):
            nonlocal replace_attempted, committed

            replace_calls.append((Path(source), Path(destination)))
            replace_attempted = True

            if len(replace_calls) == 1:
                if mode == "no_commit":
                    raise OSError("REPLACE_FAILED_BEFORE_COMMIT")

                real_replace(source, destination)
                committed = True

                if mode == "external_change":
                    target.write_bytes(external)

                raise OSError("REPLACE_REPORTED_ERROR_AFTER_COMMIT")

            return real_replace(source, destination)

        def injected_snapshot(path):
            nonlocal snapshot_interrupt_injected

            path = Path(path)

            if (
                replace_attempted
                and path == target
                and not snapshot_interrupt_injected
            ):
                snapshot_interrupt_injected = True
                raise primary_interrupt

            return real_snapshot(path)

        patch_data = {
            "version": RepairPatch.VERSION,
            "project": project.name,
            "changes": [{
                "path": "target.txt",
                "action": "replace",
                "expected_sha256": hashlib.sha256(
                    original
                ).hexdigest(),
                "content": replacement.decode("utf-8"),
            }],
        }

        repair = RepairPatch(workspace)
        primary_caught = False

        with patch.object(
            module,
            "copy_owner_group_dacl",
            lambda source, destination: None,
        ), patch.object(
            module.os,
            "replace",
            injected_replace,
        ), patch.object(
            RepairPatch,
            "_file_snapshot",
            staticmethod(injected_snapshot),
        ):
            try:
                repair.apply(
                    project,
                    patch_data,
                    lambda *args: None,
                )
                raise AssertionError("Expected KeyboardInterrupt")
            except KeyboardInterrupt as caught:
                primary_caught = caught is primary_interrupt

        actual = target.read_bytes()
        notes = getattr(primary_interrupt, "__notes__", [])

        incomplete = any(
            "rollback was incomplete" in note.lower()
            for note in notes
        )
        refusal = any(
            "refusing unsafe rollback" in note.lower()
            for note in notes
        )

        result = {
            "mode": mode,
            "replace_calls": len(replace_calls),
            "committed": committed,
            "snapshot_interrupted": snapshot_interrupt_injected,
            "primary_preserved": primary_caught,
            "actual": actual,
            "incomplete": incomplete,
            "refusal": refusal,
        }

        print(f"\n=== V14 CASE: {mode.upper()} ===")
        print("REPLACE CALLS:", result["replace_calls"])
        print("COMMIT OCCURRED:", committed)
        print("SNAPSHOT INTERRUPTED:", snapshot_interrupt_injected)
        print("PRIMARY INTERRUPT PRESERVED:", primary_caught)
        print("TARGET IS ORIGINAL:", actual == original)
        print("TARGET IS REPLACEMENT:", actual == replacement)
        print("TARGET IS EXTERNAL:", actual == external)
        print("INCOMPLETE ROLLBACK REPORTED:", incomplete)
        print("UNSAFE ROLLBACK REFUSED:", refusal)

        for note in notes:
            print("NOTE:", note)

        assert primary_caught
        assert snapshot_interrupt_injected

        if mode == "commit":
            assert committed
            assert len(replace_calls) == 2
            assert actual == original
            assert not incomplete
            assert not refusal

        elif mode == "no_commit":
            assert not committed
            assert len(replace_calls) == 1
            assert actual == original
            assert not incomplete
            assert not refusal

        elif mode == "external_change":
            assert committed
            assert len(replace_calls) == 1
            assert actual == external
            assert incomplete
            assert refusal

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

run_case("commit")
run_case("no_commit")
run_case("external_change")

after = {
    path: hashlib.sha256(path.read_bytes()).hexdigest()
    for path in protected
}

assert before == after, "A protected source file changed"

print("\n=== PROTECTED FILE INTEGRITY ===")
for path, digest in after.items():
    print(path.name, digest)

print("\nALL V14 TARGETED TESTS PASSED: 3/3")
print("PRODUCTION, V12, V13 AND V14 SOURCE UNCHANGED")
