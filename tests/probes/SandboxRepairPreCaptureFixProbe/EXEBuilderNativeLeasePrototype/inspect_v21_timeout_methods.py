import inspect
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "app" / "core"))

from exe_builder import EXEBuilder

print(inspect.getsource(EXEBuilder._run_build_process))
print("\n===== TERMINATE TREE =====")
print(inspect.getsource(EXEBuilder._terminate_process_tree))
