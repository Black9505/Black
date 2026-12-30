"""Diagnostics worker — runs diagnostics in background thread."""

import logging

from app.core.diagnostics import collect_all
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class DiagnosticsWorker(QThread):
    """Worker that collects system diagnostics."""

    completed = Signal(dict)
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self._cancelled = False

    def run(self):
        try:
            data = collect_all()
            self.completed.emit(data)
        except Exception as error:
            logger.error("DiagnosticsWorker failed: %s", error)
            self.error.emit(str(error))

    def cancel(self):
        self._cancelled = True
