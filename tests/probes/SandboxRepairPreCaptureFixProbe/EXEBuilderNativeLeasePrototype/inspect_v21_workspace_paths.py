import inspect
import sys
from pathlib import Path

root = Path(sys.argv[1])
workspace = Path(sys.argv[2])

sys.path.insert(0, str(root / "app" / "core"))

from exe_builder import EXEBuilder

print("===== CONSTRUCTOR SOURCE =====")
print(inspect.getsource(EXEBuilder.__init__))

print("\n===== SANDBOX WORKSPACE BUILDER =====")
builder = EXEBuilder(workspace_root=workspace)

for attr in (
    "workspace_root",
    "projects_root",
    "output_root",
    "work_root",
    "spec_root",
):
    value = getattr(builder, attr, None)
    print(f"{attr}: {value}")

for attr in ("projects_root", "output_root", "work_root", "spec_root"):
    value = Path(getattr(builder, attr))
    print(f"{attr}_EXISTS: {value.exists()}")

project = Path(builder.projects_root) / "V21SmokeHello"
print("SMOKE_PROJECT_FOUND:", project.is_dir())
print("SMOKE_ENTRY_FOUND:", (project / "main.py").is_file())
