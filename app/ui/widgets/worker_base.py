"""Shared widget utilities for BLACK AI DEV TEAM pages.

This module provides common base classes and factory functions used across
multiple page modules to reduce code duplication.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal


class CommandWorker(QThread):
    """Base QThread that runs shell commands in a background thread.

    All subclasses inherit the same subprocess.Popen boilerplate with
    signal-based output streaming and completion notification.

    Parameters
    ----------
    command : str | list[str]
        The shell command to execute. Can be a string (with shell=True)
        or a list of arguments (with shell=False).
    cwd : str | Path | None, optional
        Working directory for the command. Defaults to current directory.
    shell : bool, optional
        Whether to run the command through the shell. Defaults to ``True``
        for ``str`` commands, ``False`` for ``list`` commands.
    encoding : str, optional
        Text encoding for stdout/stderr. Defaults to ``"utf-8"``.
    errors : str, optional
        How to handle encoding errors. Defaults to ``"replace"``.
    """

    output = Signal(str)
    finished = Signal(int)

    def __init__(
        self,
        command: str | list[str],
        cwd: str | Path | None = None,
        shell: bool | None = None,
        encoding: str = "utf-8",
        errors: str = "replace",
    ) -> None:
        super().__init__()
        self.command = command
        self.cwd = str(cwd) if cwd else None
        # Default shell=True for str, False for list
        if shell is None:
            shell = isinstance(command, str)
        self.shell = shell
        self.encoding = encoding
        self.errors = errors

    def run(self) -> None:
        """Execute the command and stream output via signals."""
        try:
            proc = subprocess.Popen(
                self.command,
                shell=self.shell,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=self.cwd,
                encoding=self.encoding,
                errors=self.errors,
            )
            for line in proc.stdout:
                self.output.emit(line)
            proc.wait()
            self.finished.emit(proc.returncode)
        except Exception as error:
            self.output.emit(f"Error: {error}\n")
            self.finished.emit(-1)


__all__ = ["CommandWorker"]
