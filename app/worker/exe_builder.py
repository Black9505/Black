"""EXE builder worker — runs PyInstaller in Windows Sandbox."""
import logging
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class EXEBuilderWorker(QThread):
    build_completed = Signal(dict)

    def __init__(
        self,
        project_name: str,
        entry_file: str,
        app_name: str,
        onefile: bool,
        windowed: bool,
        icon_path: str | None,
        install_dependencies: bool = False,
        approved_requirements_digest: str | None = None,
    ):
        super().__init__()
        self.project_name = project_name
        self.entry_file = entry_file
        self.app_name = app_name
        self.onefile = onefile
        self.windowed = windowed
        self.icon_path = icon_path
        self.install_dependencies = install_dependencies
        self.approved_requirements_digest = approved_requirements_digest

    def run(self):
        try:
            core_dir = Path(__file__).resolve().parent.parent / "core"
            if str(core_dir) not in sys.path:
                sys.path.insert(0, str(core_dir))

            from exe_builder import EXEBuilder

            builder = EXEBuilder()
            result = builder.build_project(
                project_name=self.project_name,
                entry_file=self.entry_file,
                app_name=self.app_name or None,
                onefile=self.onefile,
                windowed=self.windowed,
                icon_path=self.icon_path or None,
                install_dependencies=self.install_dependencies,
                approved_requirements_digest=(
                    self.approved_requirements_digest
                ),
            )
            self.build_completed.emit(result)

        except Exception as exc:
            logger.error("EXEBuilderWorker failed: %s", exc)
            self.build_completed.emit({
                "success": False,
                "error": str(exc),
                "log": str(exc),
            })
