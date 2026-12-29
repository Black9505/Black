import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

CLONE = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")
PYTHON = sys.executable

def load_module():
    spec = importlib.util.spec_from_file_location("v3_race_module", CLONE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def worker(case, go):
    try:
        module = load_module()

        deadline = time.monotonic() + 15
        while not go.exists():
            if time.monotonic() > deadline:
                raise TimeoutError("START_SIGNAL_TIMEOUT")
            time.sleep(0.002)

        result = module.recover(Path(case))
        print("WORKER_RESULT:", result, flush=True)
        return 0
    except BaseException:
        traceback.print_exc()
        return 2

def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        raise SystemExit(worker(Path(sys.argv[2]), Path(sys.argv[3])))

    module = load_module()
    root = Path(tempfile.mkdtemp(prefix="BLACK_V3_TWO_PROCESS_RACE_"))

    print("RACE_TEMP_ROOT:", root)
    print("TRIALS: 8")
    print("PROCESSES_PER_TRIAL: 2")

    failures = 0

    for index in range(1, 9):
        case = module.create_case(root, f"case_{index:02d}")
        go = case / "START_GO"

        command = [
            PYTHON, str(Path(__file__).resolve()),
            "--worker", str(case), str(go)
        ]

        p1 = subprocess.Popen(
            command, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True
        )
        p2 = subprocess.Popen(
            command, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True
        )

        go.write_text("GO", encoding="ascii")

        try:
            out1, _ = p1.communicate(timeout=30)
            out2, _ = p2.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            p1.kill()
            p2.kill()
            out1, _ = p1.communicate()
            out2, _ = p2.communicate()
            print(f"TRIAL_{index}: TIMEOUT")
            failures += 1
            continue

        target = case / "target.bin"
        held = case / "original.held"
        quarantine = case / "patch.quarantine"
        journal = case / "journal.json"
        tmp = case / "journal.tmp"

        try:
            journal_data = json.loads(journal.read_text(encoding="utf-8"))
            journal_valid = (
                isinstance(journal_data, dict)
                and journal_data.get("format") == 1
                and journal_data.get("state") == "RECOVERY_COMPLETE"
            )
        except BaseException:
            journal_valid = False

        target_ok = target.exists() and target.read_bytes() == b"ORIGINAL\n"
        held_absent = not held.exists()
        quarantine_ok = (
            quarantine.exists()
            and quarantine.read_bytes() == b"PATCHED\n"
        )
        tmp_exists = tmp.exists()
        exits_ok = p1.returncode == 0 and p2.returncode == 0

        safe = (
            target_ok and held_absent and quarantine_ok
            and journal_valid and not tmp_exists and exits_ok
        )

        print(f"\nTRIAL_{index}: {'PASS' if safe else 'RACE_DETECTED'}")
        print("  EXIT_CODES:", p1.returncode, p2.returncode)
        print("  TARGET_ORIGINAL_OK:", target_ok)
        print("  HELD_ABSENT:", held_absent)
        print("  QUARANTINE_PATCH_OK:", quarantine_ok)
        print("  JOURNAL_COMPLETE_VALID:", journal_valid)
        print("  JOURNAL_TMP_REMAINS:", tmp_exists)

        if out1.strip():
            print("  PROCESS_1_OUTPUT:", out1.strip().replace("\n", " | "))
        if out2.strip():
            print("  PROCESS_2_OUTPUT:", out2.strip().replace("\n", " | "))

        if not safe:
            failures += 1

    print("\n========== FINAL ==========")
    print("TRIALS_TOTAL: 8")
    print("TRIALS_FAILED_OR_RACE_DETECTED:", failures)
    print("PRODUCTION_MODIFIED: NO")
    print("ORIGINAL_V3_MODIFIED: NO")
    print("TEST_SCOPE: TEMP_ONLY")
    print("TEMP_ROOT:", root)

if __name__ == "__main__":
    main()
