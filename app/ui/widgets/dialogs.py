"""Shared dialog utilities for BLACK AI DEV TEAM pages.

Provides helper functions for common file/directory selection dialogs
to reduce code duplication across page modules.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QWidget,
)


def select_directory(
    parent: Optional[QWidget],
    title: str,
    initial_path: str = "",
) -> str:
    """Show a directory selection dialog.

    Parameters
    ----------
    parent : QWidget | None
        Parent widget for the dialog.
    title : str
        Dialog title.
    initial_path : str, optional
        Initial directory path. Defaults to empty (current directory).

    Returns
    -------
    str
        Selected directory path, or empty string if cancelled.
    """
    path, _ = QFileDialog.getExistingDirectory(
        parent or QWidget(),
        title,
        initial_path,
    )
    return path or ""


def get_text_input(
    parent: Optional[QWidget],
    title: str,
    label: str,
    placeholder: str = "",
    text: str = "",
) -> tuple[str, bool]:
    """Show a text input dialog.

    Parameters
    ----------
    parent : QWidget | None
        Parent widget for the dialog.
    title : str
        Dialog title.
    label : str
        Label text for the input field.
    placeholder : str, optional
        Placeholder text. Defaults to empty.
    text : str, optional
        Pre-filled text. Defaults to empty.

    Returns
    -------
    tuple[str, bool]
        A tuple of (input text, confirmed boolean).
    """
    return QInputDialog.getText(
        parent or QWidget(),
        title,
        label,
        QLineEdit.PlainText,
        text,
    )


def get_existing_directory(
    parent: Optional[QWidget],
    title: str,
    directory: str = "",
    options: int = 0,
) -> str:
    """Alias for select_directory with QFileDialog parameters.

    Parameters
    ----------
    parent : QWidget | None
        Parent widget for the dialog.
    title : str
        Dialog title.
    directory : str, optional
        Initial directory path.
    options : int, optional
        QFileDialog options flag.

    Returns
    -------
    str
        Selected directory path, or empty string if cancelled.
    """
    from PySide6.QtWidgets import QFileDialog

    result = QFileDialog.getExistingDirectory(
        parent or QWidget(),
        title,
        directory,
        options,
    )
    return result or ""


__all__ = [
    "select_directory",
    "get_text_input",
    "get_existing_directory",
]
