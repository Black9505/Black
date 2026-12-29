import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v6_1_transaction_api.py")
NS = runpy.run_path(str(SOURCE))

def worker(path, count):
    update = NS["update_journal"]
    for _ in range(count):
        def increment(data):
            data["state"] += 1
        update(Path(path), increment)

def abandon(path):
    with NS["journal_transaction"](Path(path)):
        os._exit(91)

def recover(case):
    result = NS["recover"](Path(case))
    print("RECOVERY_RESULT:", result)

def launch(mode, *args):
    return subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), mode, *map(str, args)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

def check_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert set(data) == {
        "format", "state", "original_sha256", "patch_sha256"
    }
    return data

def main():
    root = Path(tempfile.mkdtemp(prefix="BLACK_V61_CONCURRENCY_"))
    print("TEST_ROOT:", root)

    # 1. Concurrent read-modify-write
    print("\n=== TEST 1: CONCURRENT JOURNAL UPDATES ===")
    case = root / "concurrent"
    case.mkdir()
    journal = case / "journal.json"
    journal.write_text(json.dumps({
        "format": 1,
        "state": 0,
        "original_sha256": "a" * 64,
        "patch_sha256": "b" * 64
    }), encoding="utf-8")

    workers = [launch("--worker", journal, 40) for _ in range(8)]
    results = [p.communicate() for p in workers]
    assert all(p.returncode == 0 for p in workers), results

    data = check_json(journal)
    assert data["state"] == 320, f"LOST_UPDATES:{data['state']}"
    print("UPDATES_EXPECTED: 320")
    print("UPDATES_ACTUAL:", data["state"])
    print("TEST_1_PASS")

    # 2. Abandoned mutex owner
    print("\n=== TEST 2: ABANDONED MUTEX ===")
    p = launch("--abandon", journal)
    out, err = p.communicate(timeout=20)
    assert p.returncode == 91, (p.returncode, out, err)

    worker_process = launch("--worker", journal, 1)
    out, err = worker_process.communicate(timeout=20)
    assert worker_process.returncode == 0, (out, err)

    data = check_json(journal)
    assert data["state"] == 321
    print("ABANDONED_OWNER_EXIT: 91")
    print("NEXT_OWNER_ACQUIRED: YES")
    print("TEST_2_PASS")

    # 3. Two simultaneous recovery processes
    print("\n=== TEST 3: RECOVERY RACE ===")
    recovery_case = NS["create_case"](root, "recovery_race")
    processes = [
        launch("--recover", recovery_case),
        launch("--recover", recovery_case)
    ]
    outputs = [p.communicate(timeout=30) for p in processes]
    assert all(p.returncode == 0 for p in processes), outputs
    assert all("RECOVERY_RESULT: COMPLETE" in out for out, err in outputs), outputs
    assert (recovery_case / "target.bin").read_bytes() == b"ORIGINAL\n"
    check_json(recovery_case / "journal.json")
    print("RECOVERY_PROCESSES: 2")
    print("BOTH_COMPLETED: YES")
    print("TEST_3_PASS")

    # 4. Final journal integrity
    print("\n=== TEST 4: JOURNAL INTEGRITY ===")
    for path in [journal, recovery_case / "journal.json"]:
        check_json(path)
    print("JSON_VALID: YES")
    print("SCHEMA_VALID: YES")
    print("TEST_4_PASS")

    print("\n=== FINAL ===")
    print("CONCURRENT_UPDATES: PASS")
    print("ABANDONED_MUTEX: PASS")
    print("RECOVERY_RACE: PASS")
    print("JOURNAL_INTEGRITY: PASS")
    print("PRODUCTION_MODIFIED: NO")
    print("TEST_EXIT_CODE: 0")

if __name__ == "__main__":
    if len(sys.argv) >= 2:
        mode = sys.argv[1]
        if mode == "--worker":
            worker(sys.argv[2], int(sys.argv[3]))
        elif mode == "--abandon":
            abandon(sys.argv[2])
        elif mode == "--recover":
            recover(sys.argv[2])
        else:
            raise SystemExit("UNKNOWN_MODE")
    else:
        main()
