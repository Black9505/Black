"""Terminal panel page widget for running shell commands."""

import logging
import os
import shlex
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QKeyEvent, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

logger = logging.getLogger(__name__)

# Dangerous patterns that could be used for command injection
DANGEROUS_PATTERNS = [
    "; rm -rf", "; rm ", "; del ", "; format",
    "| curl ", "| wget ", "&& rm ", "&& del ",
    "$(rm ", "`rm ", "${rm",
    "; powershell", "; cmd.exe", "; powershell",
]

# Allowed commands (whitelist approach for safety)
ALLOWED_COMMANDS = {
    "python", "pip", "node", "npm", "git", "dir",
    "ls", "cd", "echo", "type", "copy", "move",
    "mkdir", "rmdir", "del", "ren", "cls", "clear",
    "pythonw", "pip3", "python3",
}


class TerminalWorker(QThread):
    """Runs a shell command in a background thread and emits output lines."""

    output = Signal(str)
    finished = Signal(int)

    def __init__(self, command, cwd=None):
        super().__init__()
        self.command = command
        self.cwd = cwd or os.getcwd()

    def run(self):
        try:
            proc = subprocess.Popen(
                self.command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=self.cwd,
                encoding="utf-8",
                errors="replace",
            )
            for line in proc.stdout:
                self.output.emit(line)
            proc.wait()
            self.finished.emit(proc.returncode)
        except Exception as e:
            self.output.emit(f"Error: {e}\n")
            self.finished.emit(-1)


class TerminalPanel(QWidget):
    """A simple terminal panel for executing shell commands."""

    def __init__(self, parent=None, working_dir=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._working_dir = working_dir or os.getcwd()
        self._history = []
        self._history_index = -1
        self._current_command = None
        self._worker = None
        self._setup_ui()

    def _validate_command(self, command: str) -> tuple[bool, str]:
        """Validate command for security issues.

        Returns (is_valid, error_message).
        """
        # Strip leading/trailing whitespace
        command = command.strip()
        if not command:
            return False, "Empty command"

        # Block shell metacharacters that enable injection
        for pattern in ["&&", "||", ";", "|", "`", "$(", ">>", ">", "<"]:
            # Allow pipe in "python script.py | findstr" only for specific safe patterns
            if pattern == "|" and command.startswith("python") and "| findstr" in command:
                continue
            # Allow redirect for "python script.py > output.txt" only for specific safe patterns
            if pattern == ">" and command.startswith("python") and "> " in command:
                continue
            # Block all other metacharacters
            if pattern in command:
                return False, f"Blocked: command contains '{pattern}'"

        # Block dangerous built-ins and patterns
        cmd_lower = command.lower()
        for pattern in DANGEROUS_PATTERNS:
            if pattern.lower() in cmd_lower:
                return False, f"Blocked: command contains '{pattern.strip()}'"

        # Extract first word (command name)
        parts = command.split()
        if not parts:
            return False, "Empty command"

        cmd_name = parts[0].split("/")[-1].split("\\")[-1].lower()

        # Allow 'cd' with path
        if cmd_name == "cd":
            return True, ""

        # Check against whitelist
        if cmd_name not in ALLOWED_COMMANDS:
            return False, f"Blocked: '{cmd_name}' not in allowed commands"

        # Block dangerous argument patterns (e.g., python -c "import os; os.system(...)")
        dangerous_args = ["-c ", "-C ", "--command", "exec(", "eval(", "import os", "import subprocess"]
        args = command[len(parts[0]):].lower()
        for dangerous in dangerous_args:
            if dangerous in args:
                return False, f"Blocked: dangerous argument pattern '{dangerous.strip()}'"

        return True, ""

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        # Output area
        self.output_area = QPlainTextEdit()
        self.output_area.setReadOnly(True)
        self.output_area.setObjectName("terminalOutput")
        mono = QFont("Consolas", 10)
        if not mono.exactMatch():
            mono.setFamily("Consolas")
        self.output_area.setFont(mono)
        self.output_area.setPlaceholderText(self.language_manager.get("terminal.output_placeholder", "Command output will appear here..."))

        # Input area
        input_layout = QHBoxLayout()
        self.prompt_label = QLabel("$ ")
        self.prompt_label.setObjectName("terminalPrompt")
        self.prompt_label.setStyleSheet("font-weight: bold; color: #00aa00;")
        
        self.input_field = QLineEdit()
        self.input_field.setObjectName("terminalInput")
        self.input_field.returnPressed.connect(self._execute_command)
        self.input_field.installEventFilter(self)
        
        execute_btn = QPushButton(self.language_manager.get("terminal.run", "Run"))
        execute_btn.setObjectName("executeBtn")
        execute_btn.clicked.connect(self._execute_command)

        clear_btn = QPushButton(self.language_manager.get("terminal.clear", "Clear"))
        clear_btn.setObjectName("clearBtn")
        clear_btn.clicked.connect(self._clear_output)
        
        input_layout.addWidget(self.prompt_label)
        input_layout.addWidget(self.input_field)
        input_layout.addWidget(execute_btn)
        input_layout.addWidget(clear_btn)

        layout.addWidget(self.output_area)
        layout.addLayout(input_layout)
        
        # Welcome message
        self._append_output(f"{self.language_manager.get('terminal.ready', 'Terminal ready. Working directory:')} {self._working_dir}\n")
        self.input_field.setFocus()

    def _execute_command(self):
        """Execute the command from the input field."""
        command = self.input_field.text().strip()
        if not command:
            return

        # Validate command for security
        is_valid, error_msg = self._validate_command(command)
        if not is_valid:
            blocked_msg = self.language_manager.get("terminal.blocked", "[BLOCKED] {error}")
            self._append_output(f"{blocked_msg.format(error=error_msg)}\n")
            return

        # Add to history
        self._history.append(command)
        self._history_index = len(self._history)

        # Display command
        self._append_output(f"$ {command}\n")
        self.input_field.clear()

        # Run in background thread
        if self._worker and self._worker.isRunning():
            self._append_output(f"{self.language_manager.get('terminal.prev_running', 'Previous command still running...')}\n")
            return

        self._worker = TerminalWorker(command, cwd=self._working_dir)
        self._worker.output.connect(self._append_output)
        self._worker.finished.connect(self._on_command_finished)
        self._worker.start()

    def _append_output(self, text):
        """Append text to the output area."""
        cursor = self.output_area.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text)
        self.output_area.setTextCursor(cursor)
        # Auto-scroll
        scrollbar = self.output_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _on_command_finished(self, returncode):
        """Handle command completion."""
        exited_msg = self.language_manager.get("terminal.exited", "[Exited with code: {code}]")
        self._append_output(f"{exited_msg.format(code=returncode)}\n")

    def _clear_output(self):
        """Clear the output area."""
        self.output_area.clear()

    def eventFilter(self, obj, event):
        """Event filter for history navigation on input field."""
        from PySide6.QtCore import Qt as QtConst
        obj_match = obj is self.input_field
        evt_type = event.type()
        if obj_match and evt_type == 6:  # QEvent.KeyPress
            if event.key() == QtConst.Key_Up:
                if self._history and self._history_index > 0:
                    self._history_index -= 1
                    self.input_field.setText(self._history[self._history_index])
                    return True
            elif event.key() == QtConst.Key_Down:
                if self._history_index < len(self._history) - 1:
                    self._history_index += 1
                    self.input_field.setText(self._history[self._history_index])
                    return True
                else:
                    self._history_index = len(self._history)
                    self.input_field.clear()
                    return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        """Handle keyboard events for history navigation."""
        from PySide6.QtCore import Qt as QtConst
        
        if event.key() == QtConst.Key_Up:
            if self._history and self._history_index > 0:
                self._history_index -= 1
                self.input_field.setText(self._history[self._history_index])
        elif event.key() == QtConst.Key_Down:
            if self._history_index < len(self._history) - 1:
                self._history_index += 1
                self.input_field.setText(self._history[self._history_index])
            else:
                self._history_index = len(self._history)
                self.input_field.clear()
        else:
            super().keyPressEvent(event)

    def get_output(self):
        """Return the full terminal output as a string."""
        return self.output_area.toPlainText()

    def clear(self):
        """Clear the terminal output."""
        self._clear_output()

    def send_command(self, command):
        """Send a command programmatically."""
        # Add to history and execute without clearing input first
        self._history.append(command)
        self._history_index = len(self._history)
        self._append_output(f"$ {command}\n")
        self.input_field.clear()
        if self._worker and self._worker.isRunning():
            self._append_output(f"{self.language_manager.get('terminal.prev_running', 'Previous command still running...')}\n")
            return
        self._worker = TerminalWorker(command, cwd=self._working_dir)
        self._worker.output.connect(self._append_output)
        self._worker.finished.connect(self._on_command_finished)
        self._worker.start()

    # ------------------------------------------------------------------
    # TERMINAL SESSIONS
    # ------------------------------------------------------------------

    def save_session(self, name: str | None = None) -> str:
        """Save terminal output to a session file. Returns session path."""
        from datetime import datetime

        data_dir = Path(__file__).resolve().parents[3] / "data" / "terminal_sessions"
        data_dir.mkdir(parents=True, exist_ok=True)

        if not name:
            name = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)

        filepath = data_dir / f"{safe_name}.txt"
        filepath.write_text(self.get_output(), encoding="utf-8")
        return str(filepath)

    def load_session(self, filepath: str) -> bool:
        """Load terminal output from a session file."""
        try:
            path = Path(filepath)
            if not path.exists():
                return False
            self.output_area.setPlainText(path.read_text(encoding="utf-8"))
            return True
        except Exception:
            return False

    def list_sessions(self) -> list[dict]:
        """List saved terminal sessions."""
        data_dir = Path(__file__).resolve().parents[3] / "data" / "terminal_sessions"
        sessions = []
        if data_dir.exists():
            for f in sorted(data_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True):
                sessions.append({
                    "name": f.stem,
                    "path": str(f),
                    "size": f.stat().st_size,
                    "modified": f.stat().st_mtime,
                })
        return sessions

    def delete_session(self, filepath: str) -> bool:
        """Delete a saved session file."""
        try:
            path = Path(filepath)
            if path.exists():
                path.unlink()
                return True
        except Exception:
            pass
        return False
