from exe_builder import EXEBuilder
from native_handle_owner_lease_v21 import NativeHandleOwner

owner = NativeHandleOwner(123, lambda handle: None)
owner.close()

builder = EXEBuilder()

print("EXE_BUILDER_IMPORT_OK")
print("LEASE_IMPORT_OK")
print("LEASE_OWNER_LIFECYCLE_OK")
print("BUILDER_CLASS:", type(builder).__name__)
print("BUILDER_MODULE:", EXEBuilder.__module__)
print("LEASE_MODULE:", NativeHandleOwner.__module__)
