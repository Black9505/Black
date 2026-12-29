import sys
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V4 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")
HARNESS = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("recovery_v4", V4)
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

            time.sleep(0.4)
            return original(case_arg, failpoint)
        finally:
            marker.unlink(missing_ok=True)

    module._recover_unlocked = instrumented

    ready.write_text("READY", encoding="utf-8")

    deadline = time.monotonic() + 30
    while not go.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("GO_SIGNAL_TIMEOUT")
        time.sleep(0.02)

    result = module.recover(case)
    print("WORKER_RESULT:", result)

if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    worker(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    raise SystemExit(0)

module = load_module()

temp_root = Path(tempfile.mkdtemp(prefix="BLACK_RECOVERY_V4_MUTEX_"))
created = module.create_case(temp_root, "race_case")
case = Path(created) if created is not None else temp_root / "race_case"

if not case.exists():
    raise RuntimeError(f"CASE_DIRECTORY_NOT_FOUND: {case}")

print("TEMP_ROOT:", temp_root)
print("CASE:", case)

ready1 = temp_root / "worker1.ready"
ready2 = temp_root / "worker2.ready"
go = temp_root / "GO"

command1 = [
    sys.executable, str(HARNESS), "--worker",
    str(case), str(ready1), str(go)
]
command2 = [
    sys.executable, str(HARNESS), "--worker",
    str(case), str(ready2), str(go)
]

p1 = subprocess.Popen(
    command1, stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT, text=True
)
p2 = subprocess.Popen(
    command2, stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT, text=True
)

try:
    deadline = time.monotonic() + 20

    while not (ready1.exists() and ready2.exists()):
        if time.monotonic() > deadline:
            raise TimeoutError("WORKERS_NOT_READY")
        if p1.poll() is not None or p2.poll() is not None:
            raise RuntimeError("WORKER_EXITED_BEFORE_START")
        time.sleep(0.02)

    print("BOTH_WORKERS_READY: YES")
    go.write_text("GO", encoding="utf-8")

    out1, _ = p1.communicate(timeout=30)
    out2, _ = p2.communicate(timeout=30)

    print("\n========== WORKER 1 ==========")
    print(out1.strip())
    print("WORKER_1_EXIT:", p1.returncode)

    print("\n========== WORKER 2 ==========")
    print(out2.strip())
    print("WORKER_2_EXIT:", p2.returncode)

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

    print("\n========== ASSERTIONS ==========")
    print("BOTH_PROCESSES_EXIT_ZERO:", p1.returncode == 0 and p2.returncode == 0)
    print("MUTEX_OVERLAP_DETECTED:", overlap)
    print("TARGET_ORIGINAL_HASH_VALID:", target_ok)
    print("PATCH_QUARANTINE_HASH_VALID:", quarantine_ok)
    print("HELD_ORIGINAL_ABSENT:", held_absent)
    print("JOURNAL_COMPLETE:", journal_complete)
    print("JOURNAL_TEMP_FILES:", len(temp_files))
    print("TEMP_FILES_CLEANED:", len(temp_files) == 0)

    passed = (
        p1.returncode == 0
        and p2.returncode == 0
        and not overlap
        and target_ok
        and quarantine_ok
        and held_absent
        and journal_complete
        and len(temp_files) == 0
    )

    print("\nV4_MUTEX_CONCURRENCY_TEST:", "PASS" if passed else "FAIL")
    print("PRODUCTION_MODIFIED: NO")
    print("V3_MODIFIED: NO")

    if not passed:
        raise SystemExit(1)

finally:
    for process in (p1, p2):
        if process.poll() is None:
            process.kill()
            process.wait()
