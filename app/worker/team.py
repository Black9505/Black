"""AI Team orchestrator worker."""
import logging
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class TeamWorker(QThread):
    step = Signal(str, str)
    team_result = Signal(dict)
    team_error = Signal(str)

    def __init__(self, task: str):
        super().__init__()
        self.task = task

    def run(self):
        try:
            from agents.team import AITeamOrchestrator

            team = AITeamOrchestrator()
            results = team.run_task(
                self.task,
                on_step=lambda role, status: self.step.emit(role, status),
            )

            self.team_result.emit(results)

        except Exception as error:
            logger.error("TeamWorker failed: %s", error)
            self.team_error.emit(str(error))
