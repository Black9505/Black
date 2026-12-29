import re
import hashlib
import py_compile
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
source = root / "tests" / "_repair_recovery_v6_shared_mutex.py"
target = root / "tests" / "_repair_recovery_v6_1_transaction_api.py"

text = source.read_text(encoding="utf-8")

if "from contextlib import contextmanager" in text:
    raise SystemExit("CONTEXTMANAGER_IMPORT_ALREADY_PRESENT")

text = text.replace(
    "from pathlib import Path\n",
    "from pathlib import Path\nfrom contextlib import contextmanager\n",
    1
)

helper_and_writer = r'''
@contextmanager
def journal_transaction(path):
    """Lock the complete transaction identified by the canonical journal path."""
    path = Path(path).resolve()
    identity = str(path).casefold().encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    mutex_name = "Local\\BLACK_JOURNAL_TRANSACTION_" + digest

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p
    ]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32
    ]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.ReleaseMutex.argtypes = [ctypes.c_void_p]
    kernel32.ReleaseMutex.restype = ctypes.c_bool
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool

    handle = kernel32.CreateMutexW(None, False, mutex_name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    acquired = False
    try:
        result = kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)
        if result not in (0x00000000, 0x00000080):
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            raise RuntimeError(f"JOURNAL_MUTEX_WAIT_FAILED:{result}")

        acquired = True
        yield path

    finally:
        if acquired and not kernel32.ReleaseMutex(handle):
            print("WARNING: JOURNAL_MUTEX_RELEASE_FAILED:",
                  ctypes.get_last_error())
        kernel32.CloseHandle(handle)


def write_journal(path, data):
    path = Path(path).resolve()

    # Recursive acquisition is intentional when called from an existing
    # journal_transaction on the same thread.
    with journal_transaction(path):
        tmp = path.with_name(
            path.name + f".{os.getpid()}.{uuid.uuid4().hex}.tmp"
        )
        try:
            with open(tmp, "x", encoding="utf-8") as f:
                json.dump(data, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())

            os.replace(tmp, path)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
'''

pattern_writer = r"def write_journal\(path, data\):.*?(?=def load_journal\(path\):)"
text, n_writer = re.subn(
    pattern_writer,
    lambda _: helper_and_writer + "\n",
    text,
    count=1,
    flags=re.S
)
if n_writer != 1:
    raise SystemExit(f"WRITE_JOURNAL_REPLACEMENT_COUNT:{n_writer}")

update_api = r'''

def update_journal(path, updater):
    """Perform journal read-modify-write under one shared transaction lock."""
    with journal_transaction(path):
        data = load_journal(Path(path).resolve())
        updater(data)
        write_journal(path, data)
        return data
'''

pattern_conflict = r"(?=def conflict\(reason\):)"
text, n_update = re.subn(
    pattern_conflict,
    lambda _: update_api + "\n\n",
    text,
    count=1
)
if n_update != 1:
    raise SystemExit(f"UPDATE_API_INSERTION_COUNT:{n_update}")

recover_wrapper = r'''def recover(case, failpoint=None):
    """Serialize the complete recovery transaction using the journal lock."""
    case_path = Path(case).resolve()
    journal_path = (case_path / "journal.json").resolve()

    with journal_transaction(journal_path):
        return _recover_unlocked(case_path, failpoint)


'''

pattern_recover = r"def recover\(case, failpoint=None\):.*?(?=def create_case\(parent, name\):)"
text, n_recover = re.subn(
    pattern_recover,
    lambda _: recover_wrapper,
    text,
    count=1,
    flags=re.S
)
if n_recover != 1:
    raise SystemExit(f"RECOVER_REPLACEMENT_COUNT:{n_recover}")

if "def journal_transaction(path):" not in text:
    raise SystemExit("TRANSACTION_HELPER_MISSING")
if "def update_journal(path, updater):" not in text:
    raise SystemExit("UPDATE_API_MISSING")
if "def recover(case, failpoint=None):" not in text:
    raise SystemExit("RECOVER_MISSING")

target.write_text(text, encoding="utf-8", newline="\n")
py_compile.compile(str(target), doraise=True)

print("BUILDER_RESULT: PASS")
print("WRITE_JOURNAL_REPLACEMENTS:", n_writer)
print("UPDATE_API_INSERTIONS:", n_update)
print("RECOVER_REPLACEMENTS:", n_recover)
print("PYTHON_COMPILE: PASS")
print("V6_1_SIZE:", target.stat().st_size)
print("V6_1_SHA256:", hashlib.sha256(target.read_bytes()).hexdigest())
print("V6_SOURCE_SHA256:", hashlib.sha256(source.read_bytes()).hexdigest())
