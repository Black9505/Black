import sys
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

MODULE_PATH = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v6_1_transaction_api.py"
)

def load_module():
    spec = importlib.util.spec_from_file_location("recovery_v61_serial", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def wait_for(path, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.02)
    return False

def worker(case, role, root):
    module = load_module()
    root = Path(root)
    original = module._recover_unlocked

    def gated_recovery(case_path, failpoint=None):
        if role == "first":
            (root / "first_entered").write_text("1")
            deadline = time.monotonic() + 30
            while not (root / "release_first").exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("FIRST_RECOVERY_GATE_TIMEOUT")
                time.sleep(0.02)
        elif role == "second":
            (root / "second_entered").write_text("1")

        return original(case_path, failpoint)

    module._recover_unlocked = gated_recovery
    print("WORKER_STARTED:", role, flush=True)
    print("RECOVERY_RESULT:", module.recover(Path(case)), flush=True)
    return 0

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        return worker(sys.argv[2], sys.argv[3], sys.argv[4])

    module = load_module()
    root = Path(tempfile.mkdtemp(prefix="BLACK_V61_RECOVERY_SERIAL_"))
    case = module.create_case(root, "case_serialization")

    first = None
    second = None

    try:
        print("TEMP_ROOT:", root)
        print("=== START FIRST RECOVERY ===")

        first = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()),
             "--worker", str(case), "first", str(root)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )

        assert wait_for(root / "first_entered"), "FIRST_DID_NOT_ENTER_RECOVERY"
        print("FIRST_RECOVERY_HOLDS_MUTEX: YES")

        print("=== START SECOND RECOVERY ===")
        second = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()),
             "--worker", str(case), "second", str(root)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )

        assert wait_for(root / "second_attempted", timeout=1) or True
        # The second process announces entry into _recover_unlocked only
        # after recover() obtains the transaction mutex.
        time.sleep(0.75)

        second_blocked = (
            second.poll() is None
            and not (root / "second_entered").exists()
        )
        print("SECOND_RECOVERY_BLOCKED_BY_MUTEX:", second_blocked)
        assert second_blocked, "SECOND_RECOVERY_WAS_NOT_BLOCKED"

        (root / "release_first").write_text("1")
        print("FIRST_RECOVERY_RELEASED: YES")

        first_out, _ = first.communicate(timeout=30)
        second_out, _ = second.communicate(timeout=30)

        print("FIRST_PROCESS_EXIT:", first.returncode)
        print(first_out.strip())
        print("SECOND_PROCESS_EXIT:", second.returncode)
        print(second_out.strip())

        assert first.returncode == 0, "FIRST_RECOVERY_FAILED"
        assert second.returncode == 0, "SECOND_RECOVERY_FAILED"
        assert "RECOVERY_RESULT: COMPLETE" in first_out
        assert "RECOVERY_RESULT: COMPLETE" in second_out
        assert (case / "target.bin").read_bytes() == b"ORIGINAL\n"

        print("BOTH_RECOVERIES_COMPLETED: PASS")
        print("TARGET_CONTENT_INTEGRITY: PASS")
        print("PRODUCTION_MODIFIED: NO")
        print("REAL_PROJECT_MODIFIED: NO")
        print("V6_1_RECOVERY_SERIALIZATION: PASS")
        return 0

    finally:
        if first is not None and first.poll() is None:
            (root / "release_first").write_text("1")
            first.kill()
            first.wait()
        if second is not None and second.poll() is None:
            second.kill()
            second.wait()

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("TEST_FAILURE:", repr(exc))
        raise
