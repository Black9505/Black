import ast
import hashlib
from pathlib import Path

source_path = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_1_candidate.py"
)
target_path = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_2_candidate.py"
)

EXPECTED_SOURCE_SHA256 = (
    "E400FB9BD49AD21815AE2FBD3F28078AC0810BBCCBD890B50574784436094939"
)

def sha256(data):
    return hashlib.sha256(data).hexdigest().upper()

if target_path.exists():
    raise RuntimeError("Target already exists; refusing overwrite")

original_bytes = source_path.read_bytes()
original_hash = sha256(original_bytes)

if original_hash != EXPECTED_SOURCE_SHA256:
    raise RuntimeError(
        f"Unexpected V5.1 hash: {original_hash}"
    )

source = original_bytes.decode("utf-8-sig")

old = '''        file_handle = nt_open_relative(
            current,
            filename,
            FILE_READ_ATTRIBUTES | SYNCHRONIZE,
            FILE_NON_DIRECTORY_FILE |
            FILE_SYNCHRONOUS_IO_NONALERT
        )
'''

new = '''        file_handle = nt_open_relative(
            current,
            filename,
            FILE_READ_ATTRIBUTES | SYNCHRONIZE,
            FILE_NON_DIRECTORY_FILE |
            FILE_SYNCHRONOUS_IO_NONALERT,
            handle_sink=self._handles,
            owner=self
        )
'''

count = source.count(old)

if count != 1:
    raise RuntimeError(
        f"Expected exactly one final-file open block; found {count}"
    )

updated = source.replace(old, new, 1)

# Syntax validation before writing.
ast.parse(updated, filename=str(target_path))
compile(updated, str(target_path), "exec")

# Confirm the intended arguments are present exactly once.
if updated.count("handle_sink=self._handles,\n            owner=self") < 1:
    raise RuntimeError("Expected handle registry arguments not found")

# Confirm the original source has not changed during the build.
if sha256(source_path.read_bytes()) != EXPECTED_SOURCE_SHA256:
    raise RuntimeError("V5.1 changed during build")

target_path.write_text(updated, encoding="utf-8", newline="\n")

created_hash = sha256(target_path.read_bytes())

print("V5_2_CREATED: PASS")
print("SOURCE_V5_1_SHA256:", original_hash)
print("TARGET_V5_2_SHA256:", created_hash)
print("AST_PARSE: PASS")
print("PYTHON_COMPILE: PASS")
print("FINAL_FILE_HANDLE_REGISTRATION: PASS")
print("SOURCE_V5_1_UNCHANGED: PASS")
