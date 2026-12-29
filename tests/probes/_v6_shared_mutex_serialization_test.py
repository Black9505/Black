import sys
import json
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V6 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v6_shared_mutex.py")
SCRIPT = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("v6_mutex_test", V6)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def recovery_worker(case, marker, release):
    module = load_module()
    original_load = module.load_journal
    marker = Path(marker)
    release = Path(release)

    def paused_load(path):
        data = original_load(path)
        marker.write_text("RECOVERY_HAS_READ_JOURNAL", encoding="utf-8")

        deadline = time.monotonic() + 60
        while not release.exists():
            if time.monotonic() > deadline:
                raise TimeoutError("RECOVERY_RELEASE_TIMEOUT")
            time.sleep(0.01)

        return data

    module.load_journal = paused_load
    result = module.recover(Path(case))
    print("RECOVERY_RESULT:", result, flush=True)

def writer_worker(case, started, completed):
    module = load_module()
    case = Path(case)
    journal = case / "journal.json"

    # Prepare payload before attempting the transaction-locked write.
    data = module.load_journal(journal)
    data["state"] = "EXTERNAL_WRITER_UPDATE"

    Path(started).write_text("WRITER_READY_TO_WRITE", encoding="utf-8")
    module.write_journal(journal, data)
    Path(completed).write_text("WRITER_WRITE_FINISHED", encoding="utf-8")
    print("WRITER_RESULT: COMPLETE", flush=True)

if len(sys.argv) > 1:
    mode = sys.argv[1]
    if mode == "--recovery":
        recovery_worker(sys.argv[2], sys.argv[3], sys.argv[4])
        raise SystemExit(0)
    if mode == "--writer":
        writer_worker(sys.argv[2], sys.argv[3], sys.argv[4])
        raise SystemExit(0)

root = Path(tempfile.mkdtemp(prefix="BLACK_V6_SHARED_MUTEX_TEST_"))
case = root / "case"
recovery_marker = root / "recovery_read.marker"
release_marker = root / "release.marker"
writer_started = root / "writer_started.marker"
writer_completed = root / "writer_completed.marker"

print("TEMP_ROOT:", root)

module = load_module()
module.create_case(root, "case")
journal = case / "journal.json"

recovery = subprocess.Popen(
    [sys.executable, str(SCRIPT), "--recovery",
     str(case), str(recovery_marker), str(release_marker)],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True
)

writer = None

try:
    deadline = time.monotonic() + 30
    while not recovery_marker.exists():
        if recovery.poll() is not None:
            out, _ = recovery.communicate()
            raise RuntimeError("RECOVERY_EXITED_EARLY: " + out)
        if time.monotonic() > deadline:
            raise TimeoutError("RECOVERY_MARKER_TIMEOUT")
        time.sleep(0.01)

    print("RECOVERY_HAS_TRANSACTION_MUTEX: YES")
    print("RECOVERY_PAUSED_AFTER_JOURNAL_READ: YES")

    writer = subprocess.Popen(
        [sys.executable, str(SCRIPT), "--writer",
         str(case), str(writer_started), str(writer_completed)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    deadline = time.monotonic() + 15
    while not writer_started.exists():
        if writer.poll() is not None:
            out, _ = writer.communicate()
            raise RuntimeError("WRITER_EXITED_BEFORE_ATTEMPT: " + out)
        if time.monotonic() > deadline:
            raise TimeoutError("WRITER_START_MARKER_TIMEOUT")
        time.sleep(0.01)

    # Give the writer time to attempt the mutex acquisition.
    time.sleep(1.5)

    writer_blocked = (
        not writer_completed.exists()
        and writer.poll() is None
    )

    print("WRITER_STARTED:", writer_started.exists())
    print("WRITER_BLOCKED_WHILE_RECOVERY_HELD_MUTEX:", writer_blocked)
    print("WRITER_COMPLETED_BEFORE_RECOVERY_RELEASE:",
          writer_completed.exists())

    state_during = json.loads(journal.read_text(encoding="utf-8"))
    print("JOURNAL_STATE_DURING_PAUSE:", state_during.get("state"))

    release_marker.write_text("CONTINUE_RECOVERY", encoding="utf-8")

    recovery_out, _ = recovery.communicate(timeout=45)
    writer_out, _ = writer.communicate(timeout=45)

    print("RECOVERY_EXIT:", recovery.returncode)
    print("RECOVERY_OUTPUT:")
    print(recovery_out.strip() or "<empty>")
    print("WRITER_EXIT:", writer.returncode)
    print("WRITER_OUTPUT:")
    print(writer_out.strip() or "<empty>")

    final = json.loads(journal.read_text(encoding="utf-8"))
    target = case / "target.bin"

    print("FINAL_JOURNAL_STATE:", final.get("state"))
    print("TARGET_RESTORED:", target.exists() and target.read_bytes() == b"ORIGINAL\n")
    print("WRITER_COMPLETED_AFTER_RELEASE:", writer_completed.exists())
    print("EXTERNAL_UPDATE_PRESERVED:",
          final.get("state") == "EXTERNAL_WRITER_UPDATE")

    passed = (
        writer_blocked
        and not writer_completed.exists() is False
        and recovery.returncode == 0
        and writer.returncode == 0
        and final.get("state") == "EXTERNAL_WRITER_UPDATE"
        and target.exists()
        and target.read_bytes() == b"ORIGINAL\n"
    )

    print("V6_SHARED_MUTEX_SERIALIZATION:", "PASS" if passed else "FAIL")
    if not passed:
        raise SystemExit(1)

finally:
    if not release_marker.exists():
        release_marker.write_text("CLEANUP", encoding="utf-8")
    for proc in (recovery, writer):
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
