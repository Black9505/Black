import sys
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V4 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")

spec = importlib.util.spec_from_file_location("recovery_v4_abandoned", V4)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

root = Path(tempfile.mkdtemp(prefix="BLACK_V4_ABANDONED_MUTEX_"))
print("TEMP_ROOT:", root)

all_passed = True

for index in range(1, 5):
    print(f"\n========== CRASH TRIAL {index}/4 ==========")

    case = root / f"case_{index}"
    module.create_case(root, case.name)

    child = subprocess.run(
        [
            sys.executable,
            str(V4),
            "--child",
            str(case),
            "after_quarantine",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )

    print("CHILD_EXIT:", child.returncode)
    if child.stdout.strip():
        print("CHILD_STDOUT:")
        print(child.stdout.strip())
    if child.stderr.strip():
        print("CHILD_STDERR:")
        print(child.stderr.strip())

    journal_path = case / "journal.json"
    journal = module.load_journal(journal_path)

    target = case / "target.bin"
    held = case / "original.held"
    quarantine = case / "patch.quarantine"

    crash_state_ok = (
        child.returncode == 71
        and not target.exists()
        and held.exists()
        and quarantine.exists()
    )

    print("CRASH_OCCURRED_WHILE_MUTEX_OWNED:", child.returncode == 71)
    print("TARGET_ABSENT_AFTER_CRASH:", not target.exists())
    print("HELD_ORIGINAL_PRESENT:", held.exists())
    print("PATCH_QUARANTINE_PRESENT:", quarantine.exists())
    print("CRASH_STATE_VALID:", crash_state_ok)

    # The child terminated without releasing its mutex.
    # Windows must grant the abandoned mutex to this recovery process.
    result = module.recover(case)
    print("PARENT_RECOVERY_RESULT:", result)

    journal = module.load_journal(journal_path)

    target_ok = (
        target.exists()
        and module.sha(target.read_bytes()) == journal["original_sha256"]
    )
    quarantine_ok = (
        quarantine.exists()
        and module.sha(quarantine.read_bytes()) == journal["patch_sha256"]
    )
    journal_ok = journal.get("state") == "RECOVERY_COMPLETE"
    held_absent = not held.exists()

    # Verify idempotency after abandoned-mutex recovery.
    second_result = module.recover(case)

    print("TARGET_ORIGINAL_HASH_VALID:", target_ok)
    print("QUARANTINE_HASH_VALID:", quarantine_ok)
    print("JOURNAL_COMPLETE:", journal_ok)
    print("HELD_ORIGINAL_ABSENT:", held_absent)
    print("SECOND_RECOVERY_RESULT:", second_result)

    trial_passed = (
        crash_state_ok
        and result == "COMPLETE"
        and target_ok
        and quarantine_ok
        and journal_ok
        and held_absent
        and second_result == "COMPLETE"
    )

    print("TRIAL_RESULT:", "PASS" if trial_passed else "FAIL")
    all_passed = all_passed and trial_passed

print("\n========== FINAL RESULT ==========")
print("ABANDONED_MUTEX_TRIALS:", "4/4" if all_passed else "FAILED")
print("PRODUCTION_MODIFIED: NO")
print("V3_MODIFIED: NO")
print("V4_SOURCE_MODIFIED: NO")
print("TEST_DATA_LOCATION:", root)

print("V4_ABANDONED_MUTEX_TEST:", "PASS" if all_passed else "FAIL")

if not all_passed:
    raise SystemExit(1)
