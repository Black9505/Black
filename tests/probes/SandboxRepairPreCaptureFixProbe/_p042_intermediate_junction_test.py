import hashlib
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

candidate = Path(sys.argv[1])
expected = "3f2f63e779dce07486cf7eca90c02aa18dd5010b608481732406fe3596167c9f"

actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
print("CANDIDATE SHA256:", actual)

if actual != expected:
    raise SystemExit("STOP: candidate hash mismatch")

spec = importlib.util.spec_from_file_location(
    "p042_intermediate_junction_test",
    candidate,
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(
    prefix="p042_parent_junction_",
    dir=str(candidate.parent),
) as temporary:
    base = Path(temporary)
    target = base / "real_target"
    link = base / "parent_junction"

    target.mkdir()

    command = f'mklink /J "{link}" "{target}"'
    result = subprocess.run(
        ["cmd.exe", "/c", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    print("MKLINK EXIT CODE:", result.returncode)
    if result.stdout:
        print("MKLINK STDOUT:", result.stdout.strip())
    if result.stderr:
        print("MKLINK STDERR:", result.stderr.strip())

    if result.returncode != 0 or not link.exists():
        print("P0.4.2 RESULT: SKIPPED — junction creation unavailable")
    else:
        journal_root = link / "journal_root"
        store = module.JournalStore(journal_root, "probe_tx")

        try:
            store.create([
                {"path": "probe.txt", "before": "OLD", "after": "NEW"}
            ])
        except module.JournalError as exc:
            print("JOURNAL REJECTED PARENT JUNCTION:", type(exc).__name__, str(exc))
            print("P0.4.2 RESULT: REJECTED")
        else:
            manifest = store.manifest_path
            print("JOURNAL ACCEPTED PARENT JUNCTION: YES")
            print("MANIFEST CREATED THROUGH JUNCTION:", manifest.exists())
            print("RESOLVED MANIFEST PATH:", manifest.resolve())
            print("EXPECTED TARGET ROOT:", target.resolve())
            print("P0.4.2 RESULT: PARENT JUNCTION NOT BLOCKED")

        # Remove the junction itself, not its target directory.
        subprocess.run(
            ["cmd.exe", "/c", f'rmdir "{link}"'],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

print("P0.4.2 TEST COMPLETE")
print("CANDIDATE SOURCE WAS NOT MODIFIED")
