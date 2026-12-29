import sys
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V5 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v5_mutex_writer.py")
HARNESS = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("recovery_v5_stress", V5)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def worker(case, ready, go):
    module = load_module()
    case = Path(case)
    original = module._recover_unlocked

    def instrumented(case_arg, failpoint=None):
        marker = case / f"inside_{__import__('os').getpid()}.marker"
        marker.write_text("INSIDE", encoding="utf-8")

        try:
            active = list(case.glob("inside_*.marker"))
            if len(active) > 1:
                (case / "OVERLAP_DETECTED").write_text(
                    "\n".join(str(p) for p in active),
                    encoding="utf-8"
                )

            time.sleep(0.35)
            return original(case_arg, failpoint)
        finally:
            marker.unlink(missing_ok=True)

    module._recover_unlocked = instrumented
    ready.write_text("READY", encoding="utf-8")

    deadline = time.monotonic() + 30
    while not go.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("GO_SIGNAL_TIMEOUT")
        time.sleep(0.01)

    result = module.recover(case)
    print("WORKER_RESULT:", result)

if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    worker(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    raise SystemExit(0)

module = load_module()
root = Path(tempfile.mkdtemp(prefix="BLACK_V5_STRESS_10_"))

print("TEMP_ROOT:", root)
print("TOTAL_TRIALS: 10")
print("PROCESSES_PER_TRIAL: 2")
print("TOTAL_WORKER_PROCESSES: 20")

passed_count = 0
failed_trials = []

for index in range(1, 11):
    print(f"\n========== STRESS TRIAL {index}/10 ==========")

    case = root / f"case_{index}"
    module.create_case(root, case.name)

    if not case.exists():
        raise RuntimeError(f"CASE_NOT_CREATED: {case}")

    ready1 = root / f"ready_{index}_1"
    ready2 = root / f"ready_{index}_2"
    go = root / f"go_{index}"

    cmd1 = [
        sys.executable, str(HARNESS), "--worker",
        str(case), str(ready1), str(go)
    ]
    cmd2 = [
        sys.executable, str(HARNESS), "--worker",
        str(case), str(ready2), str(go)
    ]

    p1 = subprocess.Popen(
        cmd1, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True
    )
    p2 = subprocess.Popen(
        cmd2, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True
    )

    trial_passed = False

    try:
        deadline = time.monotonic() + 20

        while not (ready1.exists() and ready2.exists()):
            if time.monotonic() > deadline:
                raise TimeoutError("WORKERS_NOT_READY")
            if p1.poll() is not None or p2.poll() is not None:
                raise RuntimeError("WORKER_EXITED_BEFORE_GO")
            time.sleep(0.01)

        go.write_text("GO", encoding="utf-8")

        out1, _ = p1.communicate(timeout=30)
        out2, _ = p2.communicate(timeout=30)

        print("WORKER_1_EXIT:", p1.returncode)
        print("WORKER_2_EXIT:", p2.returncode)
        print("WORKER_1_OUTPUT:", out1.strip())
        print("WORKER_2_OUTPUT:", out2.strip())

        journal = module.load_journal(case / "journal.json")
        target = case / "target.bin"
        held = case / "original.held"
        quarantine = case / "patch.quarantine"

        overlap = (case / "OVERLAP_DETECTED").exists()
        temp_files = list(case.glob("journal.json.*.tmp"))

        target_ok = (
            target.exists()
            and module.sha(target.read_bytes()) == journal["original_sha256"]
        )

        quarantine_ok = (
            quarantine.exists()
            and module.sha(quarantine.read_bytes()) == journal["patch_sha256"]
        )

        held_absent = not held.exists()
        journal_complete = journal.get("state") == "RECOVERY_COMPLETE"

        trial_passed = (
            p1.returncode == 0
            and p2.returncode == 0
            and not overlap
            and target_ok
            and quarantine_ok
            and held_absent
            and journal_complete
            and len(temp_files) == 0
        )

        print("MUTEX_OVERLAP:", overlap)
        print("TARGET_HASH_VALID:", target_ok)
        print("QUARANTINE_HASH_VALID:", quarantine_ok)
        print("HELD_ABSENT:", held_absent)
        print("JOURNAL_COMPLETE:", journal_complete)
        print("JOURNAL_TEMP_COUNT:", len(temp_files))
        print("TRIAL_RESULT:", "PASS" if trial_passed else "FAIL")

    except Exception as exc:
        print("TRIAL_EXCEPTION:", repr(exc))
        failed_trials.append(index)

    finally:
        for process in (p1, p2):
            if process.poll() is None:
                process.kill()
                process.wait()

    if trial_passed:
        passed_count += 1
    elif index not in failed_trials:
        failed_trials.append(index)

print("\n========== STRESS TEST SUMMARY ==========")
print("TRIALS_TOTAL: 10")
print("TRIALS_PASSED:", passed_count)
print("TRIALS_FAILED:", 10 - passed_count)
print("FAILED_TRIAL_NUMBERS:", failed_trials)
print("WORKER_PROCESSES_TOTAL: 20")
print("PRODUCTION_MODIFIED: NO")
print("V3_MODIFIED: NO")
print("V5_SOURCE_MODIFIED: NO")
print("TEMP_ROOT:", root)

success = passed_count == 10
print("V5_MUTEX_STRESS_TEST:", "PASS" if success else "FAIL")

if not success:
    raise SystemExit(1)

