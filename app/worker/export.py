"""Project export worker — generates project package from AI Team results."""
import logging
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class ProjectExportWorker(QThread):
    package_ready = Signal(dict)
    export_error = Signal(str)

    def __init__(self, task: str, final_answer: str):
        super().__init__()
        self.task = task
        self.final_answer = final_answer

    def run(self):
        try:
            from agents.team import AITeamOrchestrator

            team = AITeamOrchestrator()
            package = team.generate_project_package(
                self.task,
                self.final_answer,
            )
            self.package_ready.emit(package)

        except Exception as error:
            logger.error("ProjectExportWorker failed: %s", error)
            self.export_error.emit(str(error))
