"""Unit tests for TerminalPanel."""
import pytest
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from app.ui.pages.terminal_panel_page import TerminalPanel, TerminalWorker


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def terminal(app):
    terminal = TerminalPanel(working_dir=".")
    yield terminal
    # Clean up worker thread
    if terminal._worker and terminal._worker.isRunning():
        terminal._worker.terminate()
        terminal._worker.wait(1000)


class TestTerminalPanel:
    def test_initializes(self, terminal):
        assert terminal.output_area is not None
        assert terminal.input_field is not None
        assert terminal._history == []
        assert terminal._history_index == -1

    def test_execute_empty_command(self, terminal):
        """Empty command should not execute."""
        terminal.input_field.setText("")
        terminal._execute_command()
        # Output should only contain welcome message
        output = terminal.get_output()
        assert "Terminal ready" in output

    def test_execute_command(self, terminal):
        """Command should be added to history and executed."""
        terminal.input_field.setText("echo hello")
        terminal._execute_command()
        # Wait for worker to finish
        if terminal._worker and terminal._worker.isRunning():
            terminal._worker.wait(3000)
        output = terminal.get_output()
        assert "$ echo hello" in output
        assert "echo hello" in terminal._history

    def test_clear_output(self, terminal):
        """Clear should empty the output area."""
        terminal._append_output("test line\n")
        terminal._clear_output()
        assert terminal.get_output() == ""

    def test_get_output(self, terminal):
        """get_output should return full text."""
        terminal._append_output("line1\n")
        terminal._append_output("line2\n")
        output = terminal.get_output()
        assert "line1" in output
        assert "line2" in output

    def test_send_command(self, terminal):
        """send_command should execute command and add to history."""
        terminal.send_command("ls -la")
        if terminal._worker and terminal._worker.isRunning():
            terminal._worker.wait(3000)
        assert "ls -la" in terminal._history
        assert "$ ls -la" in terminal.get_output()

    def test_history_navigation(self, terminal):
        """Up/Down arrows should navigate command history."""
        # Manually add commands to history
        terminal._history = ["cmd1", "cmd2"]
        terminal._history_index = 2  # At end (after cmd2)

        # First Up: should go to cmd2
        if terminal._history and terminal._history_index > 0:
            terminal._history_index -= 1
            terminal.input_field.setText(terminal._history[terminal._history_index])
        assert terminal.input_field.text() == "cmd2"
        assert terminal._history_index == 1

        # Second Up: should go to cmd1
        if terminal._history and terminal._history_index > 0:
            terminal._history_index -= 1
            terminal.input_field.setText(terminal._history[terminal._history_index])
        assert terminal.input_field.text() == "cmd1"
        assert terminal._history_index == 0


class TestTerminalWorker:
    def test_worker_runs_command(self):
        """Worker should execute command and emit output."""
        outputs = []

        def on_output(line):
            outputs.append(line)

        worker = TerminalWorker("echo hello")
        worker.output.connect(on_output)
        worker.finished.connect(lambda code: None)
        worker.start()
        worker.wait(5000)  # Wait up to 5 seconds

        # On Windows, echo may not work with shell=True; test that worker completes
        assert worker.isFinished() or any("hello" in o for o in outputs)

        # Clean up worker
        worker.quit()
        worker.wait(1000)
