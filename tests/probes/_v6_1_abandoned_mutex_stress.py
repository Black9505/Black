import os
import sys
import json
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v6_1_transaction_api.py"
)

def load_module():
    spec = importlib.util.spec_from_file_location("recovery_v61_stress", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def make_journal(path, state):
    path.write_text(json.dumps({
        "format": 1,
        "state": str(state),
        "original_sha256": "a" * 64,
        "patch_sha256": "b" * 64
    }), encoding="utf-8")

def abandon_worker(journal, marker):
    module = load_module()
    with module.journal_transaction(Path(journal)):
        Path(marker).write_text("MUTEX_OWNED", encoding="utf-8")
        os._exit(77)

def increment_worker(journal, count):
    module = load_module()

    for _ in range(int(count)):
        def increment(data):
            data["state"] = str(int(data["state"]) + 1)

        module.update_journal(Path(journal), increment)

    print("INCREMENT_WORKER_COMPLETE:", count)
    return 0

def main():
    root = Path(tempfile.mkdtemp(prefix="BLACK_V61_ABANDON_STRESS_"))
    print("TEMP_ROOT:", root)

    # Test 1: process dies while owning the named mutex.
    print("\n=== TEST 1: ABANDONED MUTEX RECOVERY ===")

    abandoned_journal = root / "abandoned.json"
    marker = root / "owner.marker"
    make_journal(abandoned_journal, 0)

    owner = subprocess.Popen([
        sys.executable, str(Path(__file__).resolve()),
        "--abandon", str(abandoned_journal), str(marker)
    ])

    deadline = time.monotonic() + 15
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.05)

    assert marker.exists(), "OWNER_NEVER_ACQUIRED_MUTEX"

    owner_code = owner.wait(timeout=15)
    print("ABANDONED_OWNER_EXIT:", owner_code)
    assert owner_code == 77, "OWNER_DID_NOT_CRASH_AS_EXPECTED"

    module = load_module()

    def after_abandon(data):
        data["state"] = str(int(data["state"]) + 1)

    recovered = module.update_journal(abandoned_journal, after_abandon)
    abandoned_state = json.loads(
        abandoned_journal.read_text(encoding="utf-8")
    )["state"]

    print("UPDATE_AFTER_ABANDONED_MUTEX:", abandoned_state)
    assert abandoned_state == "1", "ABANDONED_MUTEX_RECOVERY_FAILED"
    print("WAIT_ABANDONED_RECOVERY: PASS")

    # Test 2: 8 processes, 20 read-modify-write operations each.
    print("\n=== TEST 2: MULTIPROCESS STRESS ===")

    stress_journal = root / "stress.json"
    make_journal(stress_journal, 0)

    workers = 8
    increments_per_worker = 20
    processes = []

    for index in range(workers):
        process = subprocess.Popen([
            sys.executable, str(Path(__file__).resolve()),
            "--increment", str(stress_journal),
            str(increments_per_worker)
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        processes.append((index, process))

    all_ok = True

    for index, process in processes:
        try:
            stdout, stderr = process.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            print("WORKER_TIMEOUT:", index)
            all_ok = False
            continue

        print(
            "WORKER", index,
            "EXIT:", process.returncode,
            "OUTPUT:", stdout.strip()
        )

        if stderr.strip():
            print("WORKER_STDERR:", index, stderr.strip())

        if process.returncode != 0:
            all_ok = False

    final_data = json.loads(stress_journal.read_text(encoding="utf-8"))
    final_state = int(final_data["state"])
    expected = workers * increments_per_worker

    print("WORKERS:", workers)
    print("INCREMENTS_PER_WORKER:", increments_per_worker)
    print("EXPECTED_FINAL_STATE:", expected)
    print("ACTUAL_FINAL_STATE:", final_state)

    assert all_ok, "ONE_OR_MORE_STRESS_WORKERS_FAILED"
    assert final_state == expected, "STRESS_LOST_UPDATE"

    print("MULTIPROCESS_STRESS: PASS")
    print("NO_LOST_UPDATES: PASS")
    print("TEMP_DIRECTORY_ONLY: YES")
    print("TEST_EXIT_CODE: 0")

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--abandon":
        abandon_worker(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "--increment":
        raise SystemExit(increment_worker(sys.argv[2], sys.argv[3]))
    else:
        main()
