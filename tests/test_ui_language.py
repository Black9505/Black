"""UI tests for LanguageManager and translation system."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestLanguageManager:
    """Tests for LanguageManager class."""

    def test_language_manager_created(self):
        """LanguageManager should be created without errors."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        assert lm is not None

    def test_get_existing_key(self):
        """get() should return translation for existing keys."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("app.subtitle")
        assert result is not None
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_missing_key_returns_default(self):
        """get() should return default value for missing keys."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("nonexistent.key", "default_value")
        assert result == "default_value"

    def test_get_missing_key_returns_key_itself(self):
        """get() should return the key itself when not found."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("nonexistent.key")
        assert result == "nonexistent.key"

    def test_get_chat_sessions(self):
        """Should get chat sessions translation."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("chat.sessions")
        assert result is not None

    def test_get_chat_input_placeholder(self):
        """Should get chat input placeholder."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("chat.input_placeholder")
        assert result is not None

    def test_get_projects_intro(self):
        """Should get projects intro translation."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("projects.intro")
        assert result is not None

    def test_get_ai_team_task_label(self):
        """Should get AI team task label."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("ai_team.task_label")
        assert result is not None

    def test_get_settings_language(self):
        """Should get settings language translation."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("settings.language")
        assert result is not None

    def test_get_diagnostics_title(self):
        """Should get diagnostics title."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        result = lm.get("diagnostics.title", "ДИАГНОСТИКА")
        assert result is not None


class TestLanguageManagerIntegration:
    """Integration tests for LanguageManager with UI components."""

    def test_language_manager_get_with_format(self):
        """get() should work with format strings."""
        from app.core.language_manager import LanguageManager

        lm = LanguageManager()
        # Test with format string
        result = lm.get("projects.created_body").format(
            name="test_project", path="/test/path"
        )
        assert result is not None


class TestTranslationFiles:
    """Tests for translation file structure."""

    def test_translation_files_exist(self, app_root):
        """Translation files should exist."""
        translations_dir = app_root / "app" / "data" / "translations"
        assert translations_dir.exists()

    def test_app_json_exists(self, app_root):
        """app.json translation file should exist."""
        translations_dir = app_root / "app" / "data" / "translations"
        app_json = translations_dir / "app.json"
        assert app_json.exists()

    def test_chat_json_exists(self, app_root):
        """chat translations should exist in pages.json."""
        translations_dir = app_root / "app" / "data" / "translations"
        # Chat translations are in pages.json, not chat.json
        pages_json = translations_dir / "pages.json"
        assert pages_json.exists()

    def test_projects_json_exists(self, app_root):
        """projects translations should exist."""
        translations_dir = app_root / "app" / "data" / "translations"
        projects_json = translations_dir / "projects.json"
        assert projects_json.exists()

    def test_settings_json_exists(self, app_root):
        """settings translations should exist."""
        translations_dir = app_root / "app" / "data" / "translations"
        settings_json = translations_dir / "settings.json"
        assert settings_json.exists()

    def test_dashboard_json_exists(self, app_root):
        """dashboard translations should exist."""
        translations_dir = app_root / "app" / "data" / "translations"
        dashboard_json = translations_dir / "dashboard.json"
        assert dashboard_json.exists()

    def test_translation_files_are_valid_json(self, app_root):
        """All translation files should be valid JSON with UTF-8 encoding."""
        import json

        translations_dir = app_root / "app" / "data" / "translations"
        for json_file in translations_dir.glob("*.json"):
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert isinstance(data, dict)
