import os
import tempfile
from pathlib import Path

root = Path(__file__).parent
target = root / "target.txt"

target.write_text("ORIGINAL", encoding="utf-8")

fd, temp_name = tempfile.mkstemp(
    prefix=".identity_probe_",
    suffix=".tmp",
    dir=str(root),
)
temp = Path(temp_name)

with os.fdopen(fd, "wb") as stream:
    stream.write(b"REPLACEMENT")
    stream.flush()
    os.fsync(stream.fileno())

before = temp.stat()
before_id = (before.st_dev, before.st_ino)

print("TEMP ID BEFORE REPLACE:", before_id)

os.replace(temp, target)

after = target.stat()
after_id = (after.st_dev, after.st_ino)

print("TARGET ID AFTER REPLACE:", after_id)
print("IDENTITY PRESERVED:", before_id == after_id)
print("TARGET CONTENT:", target.read_text(encoding="utf-8"))
print("TEMP STILL EXISTS:", temp.exists())