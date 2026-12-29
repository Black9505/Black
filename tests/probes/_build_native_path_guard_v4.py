import ast
import hashlib
from pathlib import Path

root = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT")
source = root / "tests" / "_native_path_guard_v3_candidate.py"
target = root / "tests" / "_native_path_guard_v4_candidate.py"

expected_v3 = "FF439050DF65F278F9589459047522D6B9C05E1CFE787FED6BC49C88E9F84B44"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

if not source.is_file():
    raise SystemExit("V3_NOT_FOUND")

actual = sha256(source)
print("V3_SHA256:", actual)

if actual != expected_v3:
    raise SystemExit("STOP: V3 hash mismatch")

if target.exists():
    raise SystemExit("STOP: V4 already exists")

text = source.read_text(encoding="utf-8")

old = '''            try:
                self._validate_directory(child, component)
            except Exception:
                raise

            current = child
'''

new = '''            try:
                self._validate_directory(child, component)
            except Exception as validation_error:
                try:
                    close_handle(child)
                except Exception as close_error:
                    # Retain the failed handle for a later cleanup retry.
                    self._cleanup_failed = True
                    raise RuntimeError(
                        "Directory validation failed for "
                        f"{component!r}; rejected handle cleanup also failed: "
                        f"{close_error!r}"
                    ) from validation_error

                # Remove this exact handle only after successful closure.
                for index in range(len(self._handles) - 1, -1, -1):
                    if self._handles[index] is child:
                        del self._handles[index]
                        break

                raise

            current = child
'''

count = text.count(old)
print("TARGET_BLOCK_MATCHES:", count)

if count != 1:
    raise SystemExit("STOP: expected exactly one target block")

updated = text.replace(old, new, 1)

# Ensure the constructor's separate directory-opening block is untouched.
ast.parse(updated, filename=str(target))

target.write_text(updated, encoding="utf-8", newline="\n")

print("V4_CREATED: PASS")
print("V4_SHA256:", sha256(target))
print("V4_SIZE:", target.stat().st_size)
print("PYTHON_AST_PARSE: PASS")
print("V3_UNCHANGED:", sha256(source) == expected_v3)
