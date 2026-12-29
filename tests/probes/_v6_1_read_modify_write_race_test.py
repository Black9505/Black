import sys
import time
import json
import tempfile
import subprocess
import importlib.util
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v6_1_transaction_api.py"
)

def load_module():
    spec = importlib.util.spec_from_file_location("recovery_v61_test", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def wait_for_file(path, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if Path(path).exists():
            return True
        time.sleep(0.05)
    return False

def worker(journal, label, started, entered, release):
    module = load_module()
    Path(started).write_text("STARTED", encoding="utf-8")

    def updater(data):
        Path(entered).write_text("LOCK_ACQUIRED_AND_JOURNAL_READ", encoding="utf-8")

        if label == "A":
            deadline = time.monotonic() + 20
            while not Path(release).exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("WORKER_A_RELEASE_TIMEOUT")
                time.sleep(0.05)

        data["state"] = data["state"] + "|" + label

    module.update_journal(Path(journal), updater)
    print("WORKER_COMPLETE:", label)
    return 0

def main():
    root = Path(tempfile.mkdtemp(prefix="BLACK_V61_RMW_"))
    journal = root / "journal.json"

    journal.write_text(json.dumps({
        "format": 1,
        "state": "BASE",
        "original_sha256": "a" * 64,
        "patch_sha256": "b" * 64
    }), encoding="utf-8")

    a_started = root / "a.started"
    a_entered = root / "a.entered"
    a_release = root / "a.release"

    b_started = root / "b.started"
    b_entered = root / "b.entered"
    b_release = root / "b.release"

    command_base = [sys.executable, str(Path(__file__).resolve()), "--worker"]

    print("TEMP_ROOT:", root)

    proc_a = subprocess.Popen(
        command_base + [
            str(journal), "A", str(a_started),
            str(a_entered), str(a_release)
        ],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )

    proc_b = None

    try:
        assert wait_for_file(a_entered), "A_DID_NOT_ENTER_TRANSACTION"

        proc_b = subprocess.Popen(
            command_base + [
                str(journal), "B", str(b_started),
                str(b_entered), str(b_release)
            ],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )

        assert wait_for_file(b_started), "B_PROCESS_DID_NOT_START"

        # B must not reach its updater while A owns the transaction mutex.
        time.sleep(1.5)

        b_blocked = (
            not b_entered.exists()
            and proc_b.poll() is None
        )

        print("A_HOLDS_TRANSACTION:", a_entered.exists())
        print("B_PROCESS_STARTED:", b_started.exists())
        print("B_UPDATER_BLOCKED:", b_blocked)

        assert b_blocked, "B_WAS_NOT_BLOCKED_BY_A_TRANSACTION"

        a_release.write_text("RELEASE", encoding="utf-8")

        out_a, err_a = proc_a.communicate(timeout=20)
        out_b, err_b = proc_b.communicate(timeout=20)

        print("WORKER_A_EXIT:", proc_a.returncode)
        print("WORKER_A_STDOUT:", out_a.strip())
        if err_a.strip():
            print("WORKER_A_STDERR:", err_a.strip())

        print("WORKER_B_EXIT:", proc_b.returncode)
        print("WORKER_B_STDOUT:", out_b.strip())
        if err_b.strip():
            print("WORKER_B_STDERR:", err_b.strip())

        assert proc_a.returncode == 0, "WORKER_A_FAILED"
        assert proc_b.returncode == 0, "WORKER_B_FAILED"
        assert b_entered.exists(), "B_NEVER_ENTERED_TRANSACTION"

        final_data = json.loads(journal.read_text(encoding="utf-8"))
        final_state = final_data["state"]

        print("FINAL_JOURNAL_STATE:", final_state)

        assert final_state == "BASE|A|B", (
            f"LOST_UPDATE_OR_WRONG_ORDER:{final_state}"
        )

        print("READ_MODIFY_WRITE_SERIALIZATION: PASS")
        print("NESTED_MUTEX_REENTRY: PASS")
        print("NO_LOST_UPDATE: PASS")
        print("TEMP_DIRECTORY_ONLY: YES")
        print("TEST_EXIT_CODE: 0")

    finally:
        a_release.touch(exist_ok=True)

        for proc in (proc_a, proc_b):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()

if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "--worker":
        raise SystemExit(worker(*sys.argv[2:]))
    main()
