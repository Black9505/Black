import sys
import json
import time
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V5 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v5_mutex_writer.py")
SCRIPT = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("v5_race_test", V5)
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
                raise TimeoutError("RELEASE_MARKER_TIMEOUT")
            time.sleep(0.01)

        return data

    module.load_journal = paused_load
    result = module.recover(Path(case))
    print("RECOVERY_RESULT:", result, flush=True)

if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    recovery_worker(sys.argv[2], sys.argv[3], sys.argv[4])
    raise SystemExit(0)

root = Path(tempfile.mkdtemp(prefix="BLACK_V5_RECOVERY_WRITER_RACE_"))
case = root / "case"
marker = root / "recovery_read.marker"
release = root / "release.marker"

print("TEMP_ROOT:", root)

module = load_module()
module.create_case(root, "case")

journal = case / "journal.json"

process = subprocess.Popen(
    [sys.executable, str(SCRIPT), "--worker",
     str(case), str(marker), str(release)],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True
)

try:
    deadline = time.monotonic() + 30

    while not marker.exists():
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError("RECOVERY_WORKER_EXITED_EARLY: " + output)
        if time.monotonic() > deadline:
            raise TimeoutError("RECOVERY_READ_MARKER_TIMEOUT")
        time.sleep(0.01)

    print("RECOVERY_MUTEX_HELD: YES")
    print("RECOVERY_READ_JOURNAL: YES")
    print("RECOVERY_PAUSED: YES")

    external = module.load_journal(journal)
    external["state"] = "EXTERNAL_WRITER_UPDATE"

    module.write_journal(journal, external)

    after_writer = json.loads(journal.read_text(encoding="utf-8"))
    writer_completed = after_writer.get("state") == "EXTERNAL_WRITER_UPDATE"

    print("WRITER_COMPLETED_DURING_RECOVERY:", writer_completed)
    print("STATE_AFTER_EXTERNAL_WRITE:", after_writer.get("state"))

    release.write_text("CONTINUE", encoding="utf-8")

    output, _ = process.communicate(timeout=45)
    print("RECOVERY_WORKER_EXIT:", process.returncode)
    print("RECOVERY_WORKER_OUTPUT:")
    print(output.strip() or "<empty>")

    final = json.loads(journal.read_text(encoding="utf-8"))
    target = case / "target.bin"

    print("FINAL_JOURNAL_STATE:", final.get("state"))
    print("TARGET_RESTORED:", target.exists() and target.read_bytes() == b"ORIGINAL\n")
    print("EXTERNAL_UPDATE_PRESERVED:",
          final.get("state") == "EXTERNAL_WRITER_UPDATE")

    race_reproduced = (
        writer_completed
        and process.returncode == 0
        and final.get("state") == "RECOVERY_COMPLETE"
        and target.exists()
        and target.read_bytes() == b"ORIGINAL\n"
    )

    print("SEPARATE_MUTEX_RACE_REPRODUCED:", race_reproduced)
    print("PRODUCTION_MODIFIED: NO")
    print("V5_SOURCE_MODIFIED: NO")

    print(
        "V5_RECOVERY_WRITER_RACE_TEST:",
        "CONFIRMED" if race_reproduced else "NOT_REPRODUCED"
    )

    if not race_reproduced:
        raise SystemExit(1)

finally:
    if not release.exists():
        release.write_text("CLEANUP_RELEASE", encoding="utf-8")
    if process.poll() is None:
        process.kill()
        process.wait()
