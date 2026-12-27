import sys
from pathlib import Path

project = Path(__file__).resolve().parent
sys.path.insert(0, str(project / "app" / "core"))

from exe_builder import EXEBuilder

builder = EXEBuilder(project)

result = builder.build_project(
    project_name="BLACK_TEST_APP",
    entry_file="main.py",
    app_name="BLACK_TEST_APP",
    onefile=True,
    windowed=False,
    timeout=600
)

print("\n===== BUILD RESULT =====")
for key, value in result.items():
    print(f"{key}: {value}")

if result.get("success"):
    print("\nSUCCESS: EXE BUILD PASSED")
else:
    print("\nERROR: EXE BUILD FAILED")
    sys.exit(1)
