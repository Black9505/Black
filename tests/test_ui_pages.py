"""UI tests for individual page widgets using pytest-qt."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def language_manager():
    """Create a LanguageManager instance."""
    from app.core.language_manager import LanguageManager
    return LanguageManager()


class TestTeamPage:
    """Tests for TeamPage widget."""

    def test_team_page_created(self, qtbot, language_manager):
        """TeamPage should be created without errors."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page is not None

    def test_team_intro_label_exists(self, qtbot, language_manager):
        """TeamPage should have an intro label."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "team_intro")
        assert page.team_intro is not None

    def test_team_task_textedit_exists(self, qtbot, language_manager):
        """TeamPage should have a task text edit."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "team_task")
        assert page.team_task is not None

    def test_team_start_button_exists(self, qtbot, language_manager):
        """TeamPage should have a start button."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "team_start_button")
        assert page.team_start_button is not None

    def test_team_tabs_exist(self, qtbot, language_manager):
        """TeamPage should have tab widget with role tabs."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "team_tabs")
        assert hasattr(page, "team_role_tabs")
        assert "ARCHITECT" in page.team_role_tabs
        assert "CODER" in page.team_role_tabs
        assert "REVIEWER" in page.team_role_tabs
        assert "DEBUGGER" in page.team_role_tabs

    def test_team_outputs_exist(self, qtbot, language_manager):
        """TeamPage should have output text edits for each role."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "team_outputs")
        for role in ("ARCHITECT", "CODER", "REVIEWER", "DEBUGGER"):
            assert role in page.team_outputs
            assert page.team_outputs[role] is not None

    def test_get_task_empty(self, qtbot, language_manager):
        """get_task should return empty string when no task entered."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page.get_task() == ""

    def test_get_task_with_text(self, qtbot, language_manager):
        """get_task should return entered text."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        page.team_task.setPlainText("Test task description")
        assert page.get_task() == "Test task description"

    def test_get_task_strips_whitespace(self, qtbot, language_manager):
        """get_task should strip leading/trailing whitespace."""
        from app.ui.pages.team_page import TeamPage

        page = TeamPage(language_manager=language_manager)
        qtbot.addWidget(page)
        page.team_task.setPlainText("  Test task  \n")
        assert page.get_task() == "Test task"


class TestSettingsPage:
    """Tests for SettingsPage widget."""

    def test_settings_page_created(self, qtbot, language_manager):
        """SettingsPage should be created without errors."""
        from app.ui.pages.settings_page import SettingsPage

        page = SettingsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page is not None

    def test_language_combobox_exists(self, qtbot, language_manager):
        """SettingsPage should have a language combobox."""
        from app.ui.pages.settings_page import SettingsPage

        page = SettingsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "language_combo")
        assert page.language_combo is not None

    def test_language_combobox_has_items(self, qtbot, language_manager):
        """Language combobox should have language options."""
        from app.ui.pages.settings_page import SettingsPage

        page = SettingsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        count = page.language_combo.count()
        assert count > 0

    def test_scan_button_exists(self, qtbot, language_manager):
        """SettingsPage should have a scan button."""
        from app.ui.pages.settings_page import SettingsPage

        page = SettingsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "scan_button")
        assert page.scan_button is not None

    def test_models_list_exists(self, qtbot, language_manager):
        """SettingsPage should have a models list."""
        from app.ui.pages.settings_page import SettingsPage

        page = SettingsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "models_list")
        assert page.models_list is not None


class TestBuildPage:
    """Tests for BuildPage widget."""

    def test_build_page_created(self, qtbot, language_manager):
        """BuildPage should be created without errors."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page is not None

    def test_project_combo_exists(self, qtbot, language_manager):
        """BuildPage should have a project selector."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_project_combo")
        assert page.build_project_combo is not None

    def test_entry_input_exists(self, qtbot, language_manager):
        """BuildPage should have an entry file input."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_entry_input")
        assert page.build_entry_input is not None
        assert page.build_entry_input.text() == "main.py"

    def test_app_name_input_exists(self, qtbot, language_manager):
        """BuildPage should have an app name input."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_app_name_input")
        assert page.build_app_name_input is not None

    def test_open_folder_button_exists(self, qtbot, language_manager):
        """BuildPage should have an open folder button."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_open_folder_button")
        assert page.build_open_folder_button is not None

    def test_icon_input_exists(self, qtbot, language_manager):
        """BuildPage should have an icon path input."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_icon_input")
        assert page.build_icon_input is not None

    def test_log_text_edit_exists(self, qtbot, language_manager):
        """BuildPage should have a log text edit."""
        from app.ui.pages.build_page import BuildPage

        page = BuildPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "build_log")
        assert page.build_log is not None
        assert page.build_log.isReadOnly() is True


class TestDiagnosticsPage:
    """Tests for DiagnosticsPage widget."""

    def test_diagnostics_page_created(self, qtbot, language_manager):
        """DiagnosticsPage should be created without errors."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page is not None

    def test_run_button_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have a run button."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "run_button")
        assert page.run_button is not None

    def test_python_status_card_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have a Python status card."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "python_status")
        assert page.python_status is not None

    def test_ollama_status_card_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have an Ollama status card."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "ollama_status")
        assert page.ollama_status is not None

    def test_gpu_status_card_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have a GPU status card."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "gpu_status")
        assert page.gpu_status is not None

    def test_memory_status_card_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have a memory status card."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "memory_status")
        assert page.memory_status is not None

    def test_details_text_edit_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have a details text edit."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "details_text")
        assert page.details_text is not None
        assert page.details_text.isReadOnly() is True

    def test_run_diagnostics_method_exists(self, qtbot, language_manager):
        """DiagnosticsPage should have run_diagnostics method."""
        from app.ui.pages.diagnostics_page import DiagnosticsPage

        page = DiagnosticsPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "run_diagnostics")
        assert callable(page.run_diagnostics)


class TestChangelogPage:
    """Tests for ChangelogPage widget."""

    def test_changelog_page_created(self, qtbot, language_manager):
        """ChangelogPage should be created without errors."""
        from app.ui.pages.changelog_page import ChangelogPage

        page = ChangelogPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert page is not None

    def test_changelog_text_edit_exists(self, qtbot, language_manager):
        """ChangelogPage should have a text edit for changelog content."""
        from app.ui.pages.changelog_page import ChangelogPage

        page = ChangelogPage(language_manager=language_manager)
        qtbot.addWidget(page)
        assert hasattr(page, "changelog_text")
        assert page.changelog_text is not None
