import ast
import sys
from pathlib import Path

builder = Path(sys.argv[1])
lease = Path(sys.argv[2])

for path in (builder, lease):
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    compile(tree, str(path), "exec")
    print(f"AST_COMPILE_PASS: {path.name}")

sys.path.insert(0, str(builder.parent))
from exe_builder import EXEBuilder
from native_handle_owner_lease_v21 import NativeHandleOwner

print("BUILDER_IMPORT_PASS:", EXEBuilder.__module__)
print("LEASE_IMPORT_PASS:", NativeHandleOwner.__module__)
print("BUILDER_CLASS_PASS:", EXEBuilder.__name__)

owner = NativeHandleOwner(123, lambda handle: None)
owner.close()
print("LEASE_LIFECYCLE_PASS")
