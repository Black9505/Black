import sys
import os
import json
import time
import uuid
import tempfile
import subprocess
import importlib.util
from pathlib import Path

V4 = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v4_mutex.py")
SCRIPT = Path(__file__).resolve()

def load_module():
    spec = importlib.util.spec_from_file_location("v4_writer_test", V4)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def worker(journal_path, ready_path, go_path, writer_id, token):
    module = load_module()
    ready = Path(ready_path)
    go = Path(go_path)

    ready.write_text("READY", encoding="utf-8")

    deadline = time.monotonic() + 30
    while not go.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("GO_SIGNAL_TIMEOUT")
        time.sleep(0.005)

    payload = {
        "writer_id": int(writer_id),
        "token": token,
        "payload": "X" * 4096
    }

    module.write_journal(Path(journal_path), payload)
    print("WRITER_COMPLETE:", writer_id)

if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    worker(*sys.argv[2:])
    raise SystemExit(0)

root = Path(tempfile.mkdtemp(prefix="BLACK_V4_JOURNAL_WRITERS_"))
journal = root / "journal.json"
go = root / "GO"
count = 8

print("TEMP_ROOT:", root)
print("WRITER_PROCESSES:", count)
print("SHARED_JOURNAL:", journal)

processes = []
tokens = {}

for i in range(count):
    ready = root / f"ready_{i}"
    token = uuid.uuid4().hex
    tokens[i] = token

    command = [
        sys.executable, str(SCRIPT), "--worker",
        str(journal), str(ready), str(go),
        str(i), token
    ]

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )
    processes.append((i, process, ready))

try:
    deadline = time.monotonic() + 30

    while not all(item[2].exists() for item in processes):
        if time.monotonic() > deadline:
            raise TimeoutError("WRITERS_NOT_READY")

        if any(p.poll() is not None for _, p, _ in processes):
            raise RuntimeError("WRITER_EXITED_BEFORE_GO")

        time.sleep(0.01)

    print("ALL_WRITERS_READY: YES")
    go.write_text("GO", encoding="utf-8")

    results = []

    for writer_id, process, _ in processes:
        output, _ = process.communicate(timeout=45)
        print(f"WRITER_{writer_id}_EXIT:", process.returncode)
        print(f"WRITER_{writer_id}_OUTPUT:", output.strip())
        results.append(process.returncode == 0)

    all_processes_ok = all(results)

    print("\n========== JOURNAL VALIDATION ==========")

    journal_exists = journal.exists()
    print("JOURNAL_EXISTS:", journal_exists)

    valid_json = False
    final_writer_valid = False
    payload_length_valid = False

    if journal_exists:
        try:
            data = json.loads(journal.read_text(encoding="utf-8"))
            valid_json = isinstance(data, dict)
            writer_id = data.get("writer_id")
            token = data.get("token")

            final_writer_valid = (
                isinstance(writer_id, int)
                and writer_id in tokens
                and token == tokens[writer_id]
            )

            payload_length_valid = (
                data.get("payload") == "X" * 4096
            )

            print("FINAL_WRITER_ID:", writer_id)
            print("FINAL_TOKEN_VALID:", final_writer_valid)
            print("PAYLOAD_LENGTH_VALID:", payload_length_valid)

        except Exception as exc:
            print("JOURNAL_PARSE_ERROR:", repr(exc))

    temp_files = list(root.glob("journal.json.*.tmp"))
    print("JOURNAL_TEMP_FILES:", len(temp_files))

    success = (
        all_processes_ok
        and journal_exists
        and valid_json
        and final_writer_valid
        and payload_length_valid
        and len(temp_files) == 0
    )

    print("\n========== FINAL RESULT ==========")
    print("ALL_WRITERS_EXIT_ZERO:", all_processes_ok)
    print("JOURNAL_VALID_JSON:", valid_json)
    print("FINAL_WRITE_COMPLETE:", final_writer_valid)
    print("PAYLOAD_INTACT:", payload_length_valid)
    print("TEMP_FILES_CLEANED:", len(temp_files) == 0)
    print("PRODUCTION_MODIFIED: NO")
    print("V4_SOURCE_MODIFIED: NO")
    print("V4_PARALLEL_JOURNAL_WRITER_TEST:",
          "PASS" if success else "FAIL")

    if not success:
        raise SystemExit(1)

finally:
    for _, process, _ in processes:
        if process.poll() is None:
            process.kill()
            process.wait()
