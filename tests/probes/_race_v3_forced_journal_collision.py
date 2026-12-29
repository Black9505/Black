import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

CLONE = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")

def load_module():
    spec = importlib.util.spec_from_file_location("v3_forced_race", CLONE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def worker(case, trial):
    try:
        import hashlib

        module = load_module()
        case = Path(case)
        pid = os.getpid()
        first_write = True
        original_writer = module.write_journal

        def forced_writer(path, data):
            nonlocal first_write

            if not first_write:
                return original_writer(path, data)

            first_write = False
            path = Path(path)
            tmp = path.with_suffix(".tmp")

            # Both processes open/truncate the SAME temporary file.
            with open(tmp, "w", encoding="utf-8") as f:
                marker = case / f"OPENED_{pid}"
                marker.write_text("OPEN", encoding="ascii")

                deadline = time.monotonic() + 15
                while len(list(case.glob("OPENED_*"))) < 2:
                    if time.monotonic() > deadline:
                        raise TimeoutError("BARRIER_TIMEOUT")
                    time.sleep(0.002)

                json.dump(data, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())

            os.replace(tmp, path)

        module.write_journal = forced_writer

        result = module.recover(case)
        print("WORKER_RESULT:", result, flush=True)
        return 0

    except BaseException:
        traceback.print_exc()
        return 2

def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        raise SystemExit(worker(sys.argv[2], sys.argv[3]))

    module = load_module()
    root = Path(tempfile.mkdtemp(prefix="BLACK_V3_FORCED_COLLISION_"))

    print("TEMP_ROOT:", root)
    print("TRIALS: 4")
    failures = 0

    for index in range(1, 5):
        case = module.create_case(root, f"case_{index:02d}")

        command = [
            sys.executable, str(Path(__file__).resolve()),
            "--worker", str(case), str(index)
        ]

        p1 = subprocess.Popen(
            command, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True
        )
        p2 = subprocess.Popen(
            command, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True
        )

        try:
            out1, _ = p1.communicate(timeout=30)
            out2, _ = p2.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            p1.kill()
            p2.kill()
            out1, _ = p1.communicate()
            out2, _ = p2.communicate()
            print(f"\nTRIAL_{index}: TIMEOUT")
            failures += 1
            continue

        target = case / "target.bin"
        held = case / "original.held"
        quarantine = case / "patch.quarantine"
        journal = case / "journal.json"
        tmp = case / "journal.tmp"

        try:
            j = json.loads(journal.read_text(encoding="utf-8"))
            journal_ok = j.get("state") == "RECOVERY_COMPLETE"
        except BaseException:
            journal_ok = False

        target_ok = target.exists() and target.read_bytes() == b"ORIGINAL\n"
        quarantine_ok = quarantine.exists() and quarantine.read_bytes() == b"PATCHED\n"
        held_absent = not held.exists()
        barrier_ok = len(list(case.glob("OPENED_*"))) == 2

        # Any failed worker or malformed final state is a detected race.
        safe = (
            p1.returncode == 0 and p2.returncode == 0
            and target_ok and quarantine_ok and held_absent
            and journal_ok and not tmp.exists() and barrier_ok
        )

        print(f"\nTRIAL_{index}: {'PASS' if safe else 'RACE_DETECTED'}")
        print("  EXIT_CODES:", p1.returncode, p2.returncode)
        print("  BOTH_OPENED_SHARED_TMP:", barrier_ok)
        print("  TARGET_ORIGINAL_OK:", target_ok)
        print("  QUARANTINE_PATCH_OK:", quarantine_ok)
        print("  HELD_ABSENT:", held_absent)
        print("  JOURNAL_COMPLETE:", journal_ok)
        print("  TEMP_JOURNAL_REMAINS:", tmp.exists())

        if out1.strip():
            print("  PROCESS_1:", out1.strip().replace("\n", " | "))
        if out2.strip():
            print("  PROCESS_2:", out2.strip().replace("\n", " | "))

        if not safe:
            failures += 1

    print("\n========== FINAL ==========")
    print("TRIALS_TOTAL: 4")
    print("RACES_OR_FAILURES:", failures)
    print("PRODUCTION_MODIFIED: NO")
    print("ORIGINAL_V3_MODIFIED: NO")
    print("TEST_SCOPE: TEMP_ONLY")
    print("TEMP_ROOT:", root)

if __name__ == "__main__":
    main()
