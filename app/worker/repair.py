"""Repair workers — prepare and apply auto-repair patches."""
import logging
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class RepairPrepareWorker(QThread):
    completed = Signal(object, dict)
    failed = Signal(object, str)

    def __init__(self, project_name: str, workspace_root: Path, backup_root: Path):
        super().__init__()
        self.project_name = project_name
        self.workspace_root = workspace_root
        self.backup_root = backup_root

    def run(self):
        manager = None
        try:
            agents_path = str(Path(__file__).resolve().parent.parent / "agents")
            if agents_path not in sys.path:
                sys.path.insert(0, agents_path)

            from team import AITeamOrchestrator
            orchestrator = AITeamOrchestrator()

            core_path = str(Path(__file__).resolve().parent.parent / "core")
            if core_path not in sys.path:
                sys.path.insert(0, core_path)

            from auto_repair import AutoRepairManager

            manager = AutoRepairManager(
                self.workspace_root,
                debugger=orchestrator.ask,
                backup_root=self.backup_root,
            )

            result = manager.prepare(self.project_name, timeout=60)
            self.completed.emit(manager, result)

        except Exception as error:
            logger.error("RepairPrepareWorker failed: %s", error)
            self.failed.emit(manager, str(error))


class RepairApplyWorker(QThread):
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, manager, project_name: str):
        super().__init__()
        self.manager = manager
        self.project_name = project_name

    def run(self):
        try:
            result = self.manager.apply_approved(
                self.project_name,
                approved=True,
                timeout=60,
            )
            self.completed.emit(result)
        except Exception as error:
            logger.error("RepairApplyWorker failed: %s", error)
            self.failed.emit(str(error))
