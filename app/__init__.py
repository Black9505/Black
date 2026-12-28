"""BLACK AI DEV TEAM application package."""
import sys
from pathlib import Path

__version__ = "0.1.0"

# Ensure app/ and app/core/ are importable when imported as a package.
_app_dir = Path(__file__).resolve().parent
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))
_core_dir = _app_dir / "core"
if str(_core_dir) not in sys.path:
    sys.path.insert(0, str(_core_dir))
_agents_dir = _app_dir / "agents"
if str(_agents_dir) not in sys.path:
    sys.path.insert(0, str(_agents_dir))
