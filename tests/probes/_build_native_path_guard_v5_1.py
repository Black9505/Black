import ast
import hashlib
import py_compile
from pathlib import Path

source = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_candidate.py"
)
target = Path(
    r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_native_path_guard_v5_1_candidate.py"
)

EXPECTED = (
    "18FD9ADAA863154C7D4F6255EA5AA0F733C036BDCCE9B2419C0D57455D0FA1E4"
)

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

actual = sha256(source)
if actual != EXPECTED:
    raise SystemExit(
        f"V5_HASH_MISMATCH: expected={EXPECTED}, actual={actual}"
    )

if target.exists():
    raise SystemExit("V5_1_TARGET_ALREADY_EXISTS")

text = source.read_text(encoding="utf-8")

old = '''def nt_success(status):
    """NT_SUCCESS: signed NTSTATUS is nonnegative."""
    return int(status) >= 0
'''

new = '''def nt_success(status):
    """NT_SUCCESS with explicit 32-bit NTSTATUS normalization."""
    value = int(status) & 0xFFFFFFFF
    if value & 0x80000000:
        value -= 0x100000000
    return value >= 0
'''

if text.count(old) != 1:
    raise SystemExit("NT_SUCCESS_SOURCE_PATTERN_MISMATCH")

text = text.replace(old, new, 1)

ast.parse(text)
target.write_text(text, encoding="utf-8", newline="\n")
py_compile.compile(str(target), doraise=True)

print("V5_1_CREATED: PASS")
print("V5_SHA256:", sha256(source))
print("V5_1_SHA256:", sha256(target))
print("AST_PARSE: PASS")
print("PY_COMPILE: PASS")
print("V5_UNCHANGED: PASS")
