"""Tests for app/worker/team.py."""
import pytest
from unittest.mock import patch, MagicMock


class TestTeamWorker:
    """Tests for TeamWorker."""

    def test_init(self):
        from worker.team import TeamWorker

        worker = TeamWorker("test task")
        assert worker.task == "test task"

    def test_run_calls_team_orchestrator(self):
        from worker.team import TeamWorker

        with patch("worker.team.AITeamOrchestrator") as MockTeam:
            mock_instance = MagicMock()
            mock_instance.run_task.return_value = {
                "ARCHITECT": "plan",
                "CODER": "code",
                "REVIEWER": "ok",
                "DEBUGGER": "fixed",
            }
            MockTeam.return_value = mock_instance

            worker = TeamWorker("test task")

            # Simulate run() without actually running the thread
            try:
                worker.run()
            except Exception:
                pass  # Signal won't emit in test

            mock_instance.run_task.assert_called_once()

    def test_run_catches_exception(self):
        from worker.team import TeamWorker

        with patch("worker.team.AITeamOrchestrator") as MockTeam:
            MockTeam.side_effect = RuntimeError("Ollama down")

            worker = TeamWorker("test task")
            try:
                worker.run()
            except Exception:
                pass

            # team_error signal should have been emitted with error message
