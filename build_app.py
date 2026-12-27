import subprocess
import sys
from pathlib import Path

from app.core.exe_builder import EXEBuilder


ROOT = Path(__file__).resolve().parent
APP_NAME = "BLACK_AI_DEV_TEAM"
DIST_DIR = ROOT / "dist" / "app"
WORK_DIR = ROOT / "build" / "app_work"
SPEC_DIR = ROOT / "build" / "app_specs"


def build_application():
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        "--paths",
        str(ROOT / "app"),
        "--paths",
        str(ROOT / "app" / "core"),
        "--paths",
        str(ROOT / "app" / "agents"),
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(WORK_DIR),
        "--specpath",
        str(SPEC_DIR),
        str(ROOT / "app" / "main.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True, shell=False)

    executable = DIST_DIR / f"{APP_NAME}.exe"
    if not executable.is_file():
        raise FileNotFoundError(
            f"PyInstaller did not create the expected executable: {executable}"
        )

    launcher = EXEBuilder._write_runtime_launcher(DIST_DIR, APP_NAME)
    return executable, launcher


if __name__ == "__main__":
    executable, launcher = build_application()
    print(f"Application built: {executable}")
    print(f"Launch using: {launcher}")
