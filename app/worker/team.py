"""AI Team orchestrator worker."""

import logging

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class TeamWorker(QThread):
    step = Signal(str, str)
    stream_event = Signal(dict)
    team_result = Signal(dict)
    team_error = Signal(str)

    def __init__(self, task: str):
        super().__init__()
        self.task = task

    def run(self):
        try:
            from app.core.streaming_team import StreamingTeamOrchestrator, StepEvent

            def on_stream(event: StepEvent) -> None:
                self.stream_event.emit(event.to_dict())
                self.step.emit(event.role, event.status)

            team = StreamingTeamOrchestrator(on_step=on_stream)
            results = team.run_task(self.task)
            self.team_result.emit(results)

        except Exception as error:
            logger.error("TeamWorker failed: %s", error)
            self.team_error.emit(str(error))
