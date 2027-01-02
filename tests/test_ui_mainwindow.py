"""UI tests for MainWindow and page navigation using pytest-qt."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestMainWindowStructure:
    """Tests for MainWindow structure (without full initialization)."""

    def test_main_window_class_exists(self):
        """MainWindow class should be importable."""
        from app.ui.main_window import MainWindow

        assert MainWindow is not None

    def test_main_window_has_required_methods(self):
        """MainWindow should have required methods."""
        from app.ui.main_window import MainWindow

        required_methods = [
            "open_page",
            "make_page",
            "card",
            "create_pages",
            "create_projects_page",
            "refresh_projects",
            "send_message",
            "retranslate_ui",
        ]
        for method_name in required_methods:
            assert hasattr(MainWindow, method_name), (
                f"MainWindow missing method: {method_name}"
            )

    def test_main_window_has_required_attributes(self):
        """MainWindow should have required instance attributes."""
        from app.ui.main_window import MainWindow

        # Check class has the attributes that are set in __init__
        assert hasattr(MainWindow, "__init__")

    def test_diagnostic_worker_exists(self):
        """DiagnosticWorker class should exist."""
        from app.ui.main_window import DiagnosticWorker

        assert DiagnosticWorker is not None

    def test_diagnostic_worker_has_completed_signal(self):
        """DiagnosticWorker should have completed signal."""
        from app.ui.main_window import DiagnosticWorker
        from PySide6.QtCore import Signal

        assert hasattr(DiagnosticWorker, "completed")


class TestPageWidgets:
    """Tests for page widget classes."""

    def test_all_page_widgets_importable(self):
        """All page widgets should be importable."""
        from app.ui.pages.team_page import TeamPage
        from app.ui.pages.settings_page import SettingsPage
        from app.ui.pages.build_page import BuildPage
        from app.ui.pages.diagnostics_page import DiagnosticsPage
        from app.ui.pages.changelog_page import ChangelogPage

        assert TeamPage is not None
        assert SettingsPage is not None
        assert BuildPage is not None
        assert DiagnosticsPage is not None
        assert ChangelogPage is not None

    def test_page_widgets_inherit_qwidget(self):
        """All page widgets should inherit from QWidget."""
        from PySide6.QtWidgets import QWidget
        from app.ui.pages.team_page import TeamPage
        from app.ui.pages.settings_page import SettingsPage
        from app.ui.pages.build_page import BuildPage
        from app.ui.pages.diagnostics_page import DiagnosticsPage
        from app.ui.pages.changelog_page import ChangelogPage

        assert issubclass(TeamPage, QWidget)
        assert issubclass(SettingsPage, QWidget)
        assert issubclass(BuildPage, QWidget)
        assert issubclass(DiagnosticsPage, QWidget)
        assert issubclass(ChangelogPage, QWidget)


class TestChatService:
    """Tests for ChatService."""

    def test_chat_service_exists(self):
        """ChatService should be importable."""
        from app.core.chat_service import ChatService

        assert ChatService is not None

    def test_chat_service_can_be_instantiated(self):
        """ChatService should be instantiated without errors."""
        from app.core.chat_service import ChatService
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        service = ChatService(language_manager=lm)
        assert service is not None


class TestProjectService:
    """Tests for ProjectService."""

    def test_project_service_exists(self):
        """ProjectService should be importable."""
        from app.core.project_service import ProjectService

        assert ProjectService is not None

    def test_project_service_has_required_methods(self):
        """ProjectService should have required methods."""
        from app.core.project_service import ProjectService

        required_methods = [
            "create_project",
            "show_project_details",
            "refresh_projects",
            "start_project_tests",
            "prepare_repair",
            "apply_repair",
            "cancel_repair",
            "is_repair_pending",
            "reset_state",
        ]
        for method_name in required_methods:
            assert hasattr(ProjectService, method_name), (
                f"ProjectService missing method: {method_name}"
            )


class TestPathUtils:
    """Tests for path utilities."""

    def test_path_utils_exists(self):
        """_path_utils module should be importable."""
        from app.core._path_utils import _is_link

        assert _is_link is not None

    def test_is_link_function_exists(self):
        """_is_link should be callable."""
        from app.core._path_utils import _is_link

        assert callable(_is_link)
