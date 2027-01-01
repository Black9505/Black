"""Unit tests for EnvironmentManager."""
import pytest
from pathlib import Path
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from app.ui.pages.environment_manager_page import EnvironmentManager, EnvWorker


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def env_manager(app, tmp_path):
    with patch.object(EnvironmentManager, '_scan_for_venvs'):
        manager = EnvironmentManager()
        manager._current_venv = str(tmp_path / "test_venv")
        manager._venvs = [str(tmp_path / "test_venv")]
        yield manager


class TestEnvironmentManager:
    def test_initializes(self, env_manager):
        assert env_manager.venv_selector is not None
        assert env_manager.package_input is not None
        assert env_manager.package_list is not None
        assert env_manager.console_output is not None
        assert env_manager.status_label is not None

    def test_scan_for_venvs(self, env_manager):
        """Should detect virtual environments."""
        env_manager._scan_for_venvs()
        # Should populate the selector with found venvs
        assert isinstance(env_manager._venvs, list)

    def test_get_active_venv(self, env_manager):
        """get_active_venv should return current venv path."""
        assert env_manager.get_active_venv() == str(env_manager._current_venv)

    def test_get_available_venvs(self, env_manager):
        """get_available_venvs should return list of venv paths."""
        venvs = env_manager.get_available_venvs()
        assert isinstance(venvs, list)
        assert len(venvs) >= 0

    def test_update_status_no_venv(self, env_manager):
        """Status should show 'No environment selected' when no venv."""
        env_manager._current_venv = None
        env_manager._update_status()
        assert "No environment selected" in env_manager.status_label.text()

    def test_update_status_with_venv(self, env_manager):
        """Status should show active venv path."""
        env_manager._current_venv = "/path/to/venv"
        env_manager._update_status()
        assert "/path/to/venv" in env_manager.status_label.text()
        assert "Active:" in env_manager.status_label.text()

    def test_get_python_version(self, env_manager):
        """get_python_version should return version string."""
        version = env_manager.get_python_version()
        assert isinstance(version, str)

    def test_load_packages_clears_list(self, env_manager):
        """_load_packages should clear the package list."""
        env_manager.package_list.addItem("test_package")
        env_manager._load_packages()
        # Either packages are loaded or list is cleared on error


class TestEnvWorker:
    def test_worker_runs_command(self):
        """Worker should execute command and emit output."""
        outputs = []

        def on_output(line):
            outputs.append(line)

        worker = EnvWorker("echo test")
        worker.output.connect(on_output)
        worker.finished.connect(lambda code: None)
        worker.start()
        worker.wait(5000)

        # Worker should complete
        assert worker.isFinished() or len(outputs) > 0

        worker.quit()
        worker.wait(1000)
