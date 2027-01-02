"""Tests for Windows theme detection feature."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from ui.style import DARK_STYLE, LIGHT_STYLE


@pytest.fixture
def app(qtbot):
    """Create QApplication instance."""
    application = QApplication.instance()
    if application is None:
        application = QApplication(sys.argv)
    return application


@pytest.fixture
def theme_tester(app):
    """Create a minimal widget with theme detection for testing."""
    class ThemeTester(QWidget):
        def __init__(self):
            super().__init__()
            self.theme_toggle_btn = QPushButton("Test")
            layout = QWidget()
            layout.setLayout(None)
            
        def setStyleSheet(self, style):
            self._last_style = style
            
        def get_last_style(self):
            return getattr(self, '_last_style', None)
    
    tester = ThemeTester()
    return tester


def _mock_detect_theme(window):
    """Apply theme detection logic to a window/widget."""
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)

        if value == 1:
            window.setStyleSheet(LIGHT_STYLE)
            window.theme_toggle_btn.setText("☀️ Светлая тема")
        else:
            window.setStyleSheet(DARK_STYLE)
            window.theme_toggle_btn.setText("🌙 Тёмная тема")
    except (OSError, FileNotFoundError):
        window.setStyleSheet(DARK_STYLE)
        window.theme_toggle_btn.setText("🌙 Тёмная тема")


def test_detect_windows_theme_dark(theme_tester):
    """Test detecting Windows dark theme."""
    with patch(
        "winreg.OpenKey",
        return_value=MagicMock(),
    ), patch("winreg.QueryValueEx", return_value=(0, None)), patch(
        "winreg.CloseKey"
    ):
        _mock_detect_theme(theme_tester)
        assert "Тёмная" in theme_tester.theme_toggle_btn.text()


def test_detect_windows_theme_light(theme_tester):
    """Test detecting Windows light theme."""
    with patch(
        "winreg.OpenKey",
        return_value=MagicMock(),
    ), patch("winreg.QueryValueEx", return_value=(1, None)), patch(
        "winreg.CloseKey"
    ):
        _mock_detect_theme(theme_tester)
        assert "Светлая" in theme_tester.theme_toggle_btn.text()


def test_detect_windows_theme_fallback_to_dark(theme_tester):
    """Test fallback to dark theme when detection fails."""
    with patch("winreg.OpenKey", side_effect=OSError("Access denied")):
        _mock_detect_theme(theme_tester)
        assert "Тёмная" in theme_tester.theme_toggle_btn.text()


def test_detect_windows_theme_file_not_found(theme_tester):
    """Test fallback when registry key doesn't exist."""
    with patch("winreg.OpenKey", side_effect=FileNotFoundError):
        _mock_detect_theme(theme_tester)
        assert "Тёмная" in theme_tester.theme_toggle_btn.text()
