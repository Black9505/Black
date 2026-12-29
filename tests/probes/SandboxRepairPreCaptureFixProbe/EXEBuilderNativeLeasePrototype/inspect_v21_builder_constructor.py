import inspect
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "app" / "core"))

from exe_builder import EXEBuilder

print("EXEBuilder.__init__:", inspect.signature(EXEBuilder.__init__))

try:
    builder = EXEBuilder()
    print("DEFAULT_CONSTRUCTOR_OK")
    print("BUILDER_INSTANCE:", type(builder).__name__)
except Exception as exc:
    print("DEFAULT_CONSTRUCTOR_FAILED:", repr(exc))
    raise

print("\nBUILD_PROJECT_SOURCE:")
print(inspect.getsource(EXEBuilder.build_project))
