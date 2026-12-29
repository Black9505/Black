import ast
import inspect
import sys
from pathlib import Path

root = Path(sys.argv[1])
core = root / "app" / "core"

sys.path.insert(0, str(core))

import exe_builder
from exe_builder import EXEBuilder
from native_handle_owner_lease_v21 import NativeHandleOwner

print("BUILDER_FILE:", Path(exe_builder.__file__).resolve())
print("BUILDER_CLASS:", EXEBuilder.__name__)
print("BUILD_PROJECT_SIGNATURE:", inspect.signature(EXEBuilder.build_project))
print("RUN_BUILD_PROCESS_SIGNATURE:", inspect.signature(EXEBuilder._run_build_process))
print("TERMINATE_TREE_SIGNATURE:", inspect.signature(EXEBuilder._terminate_process_tree))
print("LEASE_CLASS:", NativeHandleOwner.__name__)

for path in (core / "exe_builder.py", core / "native_handle_owner_lease_v21.py"):
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    compile(tree, str(path), "exec")
    print("AST_COMPILE_PASS:", path.name)

print("\nPOSSIBLE_EXISTING_SMOKE_PROJECTS:")
for path in root.rglob("*V21SmokeHello*"):
    if path.is_dir():
        print(path)
