"""Toast notifications — non-blocking popup messages for the UI.

Provides a lightweight notification system that displays temporary
messages in the corner of the window without blocking user interaction.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QGraphicsOpacityEffect, QVBoxLayout, QWidget

logger = logging.getLogger(__name__)

__all__ = [
    "ToastLevel",
    "ToastNotification",
    "ToastManager",
]


class ToastLevel(Enum):
    """Severity level for toast notifications."""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


# Color scheme per level.
_TOAST_COLORS = {
    ToastLevel.INFO: {
        "bg": "#2196F3",
        "text": "#FFFFFF",
    },
    ToastLevel.SUCCESS: {
        "bg": "#4CAF50",
        "text": "#FFFFFF",
    },
    ToastLevel.WARNING: {
        "bg": "#FF9800",
        "text": "#FFFFFF",
    },
    ToastLevel.ERROR: {
        "bg": "#F44336",
        "text": "#FFFFFF",
    },
}

_DEFAULT_DURATION_MS: int = 4000


class ToastNotification(QWidget):
    """A single toast notification widget."""

    closed = Signal()

    def __init__(
        self,
        message: str,
        level: ToastLevel = ToastLevel.INFO,
        duration_ms: int = _DEFAULT_DURATION_MS,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.BypassWindowManagerHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        # Opacity effect for fade animation.
        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        self._opacity.setOpacity(0.0)

        # Message label.
        self._label = QLabel(message, self)
        self._label.setStyleSheet(
            "color: %s; font-size: 13px; font-weight: bold; padding: 10px 16px;"
            % _TOAST_COLORS[level]["text"]
        )
        self._label.setFont(QFont("Segoe UI", 11))

        # Container layout.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)

        # Background style.
        self.setStyleSheet(
            "background-color: %s; border-radius: 8px;"
            % _TOAST_COLORS[level]["bg"]
        )

        # Auto-close timer.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._timer.start(duration_ms)

        # Fade in.
        self._fade_in()

    def _fade_in(self) -> None:
        """Animate opacity from 0 to 1."""
        from PySide6.QtCore import QPropertyAnimation  # noqa: F811

        animation = QPropertyAnimation(self._opacity, b"opacity")
        animation.setDuration(300)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.start()

    def _fade_out(self) -> None:
        """Animate opacity from 1 to 0, then close."""
        from PySide6.QtCore import QPropertyAnimation  # noqa: F811

        animation = QPropertyAnimation(self._opacity, b"opacity")
        animation.setDuration(300)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.finished.connect(self.close)
        animation.start()


class ToastManager(QObject):
    """Manages toast notifications for a parent widget.

    Displays toasts in the bottom-right corner, stacking vertically
    if multiple are shown simultaneously.
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._parent = parent
        self._toasts: list[ToastNotification] = []
        self._max_visible: int = 4

    def show(
        self,
        message: str,
        level: ToastLevel = ToastLevel.INFO,
        duration_ms: int = _DEFAULT_DURATION_MS,
    ) -> None:
        """Display a toast notification.

        Parameters
        ----------
        message : str
            The notification text.
        level : ToastLevel
            Severity level (affects color).
        duration_ms : int
            How long to show the toast (milliseconds).
        """
        toast = ToastNotification(
            message=message,
            level=level,
            duration_ms=duration_ms,
            parent=self._parent,
        )
        toast.closed.connect(self._on_toast_closed)
        self._toasts.append(toast)
        self._reposition_toasts()

        # Limit visible toasts.
        if len(self._toasts) > self._max_visible:
            old = self._toasts.pop(0)
            old.close()

    def info(self, message: str, duration_ms: int = _DEFAULT_DURATION_MS) -> None:
        """Show an info toast."""
        self.show(message, ToastLevel.INFO, duration_ms)

    def success(self, message: str, duration_ms: int = _DEFAULT_DURATION_MS) -> None:
        """Show a success toast."""
        self.show(message, ToastLevel.SUCCESS, duration_ms)

    def warning(self, message: str, duration_ms: int = _DEFAULT_DURATION_MS) -> None:
        """Show a warning toast."""
        self.show(message, ToastLevel.WARNING, duration_ms)

    def error(self, message: str, duration_ms: int = _DEFAULT_DURATION_MS) -> None:
        """Show an error toast."""
        self.show(message, ToastLevel.ERROR, duration_ms)

    def _on_toast_closed(self) -> None:
        """Handle toast close event."""
        self._toasts = [t for t in self._toasts if t.isVisible()]
        self._reposition_toasts()

    def _reposition_toasts(self) -> None:
        """Reposition all visible toasts in the bottom-right corner."""
        if not self._toasts:
            return

        parent_rect = self._parent.geometry()
        toast_height = 50
        spacing = 10
        margin = 20

        for i, toast in enumerate(self._toasts):
            if not toast.isVisible():
                continue
            x = parent_rect.right() - toast.width() - margin
            y = parent_rect.bottom() - toast.height() - margin - (i * (toast_height + spacing))
            toast.move(x, y)


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------

__all__ = [
    "ToastLevel",
    "ToastNotification",
    "ToastManager",
]
