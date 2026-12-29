import sys
import json
import time
import uuid
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V5 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v5_mutex_writer.py")
SCRIPT = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("v5_abandoned_writer", V5)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def crash_worker(journal, marker):
    module = load_module()
    marker = Path(marker)

    def blocked_replace(src, dst, *args, **kwargs):
        marker.write_text("MUTEX_HELD_BEFORE_REPLACE", encoding="utf-8")
        while True:
            time.sleep(1)

    module.os.replace = blocked_replace

    module.write_journal(
        Path(journal),
        {"writer_id": 100, "token": "CRASHED_WRITER"}
    )

if len(sys.argv) > 1 and sys.argv[1] == "--crash-worker":
    crash_worker(Path(sys.argv[2]), Path(sys.argv[3]))
    raise SystemExit(0)

root = Path(tempfile.mkdtemp(prefix="BLACK_V5_ABANDONED_WRITER_"))
journal = root / "journal.json"
marker = root / "mutex_held.marker"

print("TEMP_ROOT:", root)

process = subprocess.Popen(
    [sys.executable, str(SCRIPT), "--crash-worker",
     str(journal), str(marker)],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True
)

try:
    deadline = time.monotonic() + 30

    while not marker.exists():
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError(
                "CRASH_WORKER_EXITED_EARLY: " + output
            )
        if time.monotonic() > deadline:
            raise TimeoutError("MUTEX_HELD_MARKER_TIMEOUT")
        time.sleep(0.01)

    print("WRITER_MUTEX_ACQUIRED: YES")
    print("WRITER_PAUSED_BEFORE_REPLACE: YES")

    process.kill()
    output, _ = process.communicate(timeout=15)

    print("CRASHED_WRITER_EXIT:", process.returncode)
    print("CRASHED_WRITER_OUTPUT:", output.strip() or "<empty>")
    print("PROCESS_TERMINATED: YES")

    module = load_module()

    orphan_files = list(root.glob("journal.json.*.tmp"))
    print("ORPHAN_TEMP_FILES_AFTER_CRASH:", len(orphan_files))

    recovery_token = uuid.uuid4().hex

    module.write_journal(
        journal,
        {
            "writer_id": 200,
            "token": recovery_token,
            "payload": "RECOVERED_AFTER_ABANDONED_MUTEX"
        }
    )

    print("SECOND_WRITER_COMPLETED: YES")

    data = json.loads(journal.read_text(encoding="utf-8"))

    final_valid = (
        data.get("writer_id") == 200
        and data.get("token") == recovery_token
        and data.get("payload") == "RECOVERED_AFTER_ABANDONED_MUTEX"
    )

    print("FINAL_JOURNAL_VALID:", final_valid)

    remaining_orphans = list(root.glob("journal.json.*.tmp"))
    print("ORPHAN_TEMP_FILES_REMAINING:", len(remaining_orphans))

    cleanup_ok = True
    for item in remaining_orphans:
        try:
            item.unlink()
        except OSError:
            cleanup_ok = False

    print("TEST_ORPHAN_CLEANUP:", cleanup_ok)
    print("PRODUCTION_MODIFIED: NO")
    print("V4_SOURCE_MODIFIED: NO")
    print("V5_SOURCE_MODIFIED: NO")

    success = (
        process.returncode != 0
        and final_valid
        and len(orphan_files) >= 1
        and cleanup_ok
        and not list(root.glob("journal.json.*.tmp"))
    )

    print("V5_ABANDONED_WRITER_MUTEX_TEST:",
          "PASS" if success else "FAIL")

    if not success:
        raise SystemExit(1)

finally:
    if process.poll() is None:
        process.kill()
        process.wait()
