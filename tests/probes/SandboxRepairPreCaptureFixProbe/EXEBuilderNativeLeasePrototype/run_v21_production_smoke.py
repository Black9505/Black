import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
workspace = Path(sys.argv[2]).resolve()

builder_file = root / "app" / "core" / "exe_builder.py"
lease_file = root / "app" / "core" / "native_handle_owner_lease_v21.py"

expected_builder = "2C58CDF77B93CAC414484BD8DEB5C2B2AA3821F1445D5D448BC0D6D3AF956CD4"
expected_lease = "B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04"

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

print("===== PRE-BUILD INTEGRITY =====")
before_builder = sha256(builder_file)
before_lease = sha256(lease_file)
print("BUILDER_SHA256:", before_builder)
print("LEASE_SHA256:", before_lease)

if before_builder != expected_builder or before_lease != expected_lease:
    raise RuntimeError("Production source hash mismatch; build aborted.")

sys.path.insert(0, str(root / "app" / "core"))

import exe_builder
from exe_builder import EXEBuilder

print("\n===== IMPORT ORIGIN =====")
print("MODULE_FILE:", Path(exe_builder.__file__).resolve())
if Path(exe_builder.__file__).resolve() != builder_file.resolve():
    raise RuntimeError("Wrong exe_builder module imported.")

builder = EXEBuilder(workspace_root=workspace)

print("\n===== PRODUCTION V21 SANDBOX BUILD =====")
result = builder.build_project(
    project_name="V21SmokeHello",
    entry_file="main.py",
    app_name="V21SmokeHello",
    onefile=True,
    windowed=False,
    timeout=180,
)

for key in (
    "success", "project", "app_name", "return_code",
    "exe_path", "output_dir", "error", "report_path",
):
    if key in result:
        print(f"{key}: {result[key]}")

print("BUILD_LOG_TAIL:")
print((result.get("log") or "")[-5000:])

if not result.get("success"):
    raise RuntimeError("Production V21 smoke build failed.")

exe = Path(result["exe_path"]).resolve()
if not exe.is_file():
    raise RuntimeError(f"EXE not found: {exe}")

print("\n===== EXECUTABLE RUNTIME TEST =====")
run = subprocess.run(
    [str(exe)],
    cwd=str(exe.parent),
    capture_output=True,
    text=True,
    timeout=30,
)
print("EXE_EXIT_CODE:", run.returncode)
print("EXE_STDOUT:", run.stdout.strip())
print("EXE_STDERR:", run.stderr.strip())

if run.returncode != 0:
    raise RuntimeError("Smoke EXE returned a non-zero exit code.")
if "V21_SMOKE_BUILD_OK" not in run.stdout:
    raise RuntimeError("Smoke EXE output marker missing.")

print("\n===== POST-BUILD INTEGRITY =====")
after_builder = sha256(builder_file)
after_lease = sha256(lease_file)
print("BUILDER_SHA256:", after_builder)
print("LEASE_SHA256:", after_lease)

if after_builder != expected_builder or after_lease != expected_lease:
    raise RuntimeError("Production source changed during smoke build.")

print("\nPRODUCTION_V21_SANDBOX_SMOKE_PASSED")
