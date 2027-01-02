"""Tests for unified application configuration store."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def temp_settings_dir(tmp_path: Path):
    """Create a temporary settings directory."""
    settings_dir = tmp_path / "data"
    settings_dir.mkdir()
    return settings_dir


@pytest.fixture
def settings_file(temp_settings_dir: Path) -> Path:
    """Return path to settings file."""
    return temp_settings_dir / "app_settings.json"


class TestLoadSettings:
    """Tests for load_settings()."""

    def test_load_settings_returns_dict(self):
        """load_settings() should return a dict."""
        from app.core.app_settings import load_settings

        result = load_settings()
        assert isinstance(result, dict)

    def test_load_settings_has_ui_key(self):
        """load_settings() should have 'ui' key."""
        from app.core.app_settings import load_settings

        with patch("app.core.app_settings.DATA_DIR") as mock_dir:
            mock_dir.parent = Path("/tmp")
            mock_dir.__truediv__ = lambda s, k: Path("/tmp/settings_test")
            # Just check structure
        result = load_settings()
        assert "ui" in result

    def test_load_settings_has_ollama_key(self):
        """load_settings() should have 'ollama' key."""
        from app.core.app_settings import load_settings

        result = load_settings()
        assert "ollama" in result

    def test_load_settings_has_app_key(self):
        """load_settings() should have 'app' key."""
        from app.core.app_settings import load_settings

        result = load_settings()
        assert "app" in result

    def test_load_settings_default_language(self):
        """Default language should be 'ru'."""
        from app.core.app_settings import load_settings

        result = load_settings()
        assert result["ui"]["language"] == "ru"

    def test_load_settings_default_theme(self):
        """Default theme should be 'dark'."""
        from app.core.app_settings import load_settings

        result = load_settings()
        assert result["ui"]["theme"] == "dark"


class TestSaveSettings:
    """Tests for save_settings()."""

    def test_save_settings_creates_file(self, temp_settings_dir, settings_file):
        """save_settings() should create the settings file."""
        from app.core.app_settings import save_settings, load_settings
        from app.core import app_settings

        with patch.object(app_settings, "DATA_DIR", temp_settings_dir):
            save_settings()
            assert settings_file.exists()

    def test_save_settings_writes_valid_json(self, temp_settings_dir, settings_file):
        """save_settings() should write valid JSON."""
        from app.core.app_settings import save_settings
        from app.core import app_settings

        with patch.object(app_settings, "DATA_DIR", temp_settings_dir):
            save_settings()
            with open(settings_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert isinstance(data, dict)


class TestGetSetting:
    """Tests for get_setting()."""

    def test_get_setting_existing_key(self):
        """get_setting() should return value for existing key."""
        from app.core.app_settings import get_setting

        result = get_setting("ui.language")
        assert result == "ru"

    def test_get_setting_nested_key(self):
        """get_setting() should handle nested keys."""
        from app.core.app_settings import get_setting

        result = get_setting("ui.theme")
        assert result == "dark"

    def test_get_setting_missing_key_returns_default(self):
        """get_setting() should return default for missing keys."""
        from app.core.app_settings import get_setting

        result = get_setting("nonexistent.key", "default_value")
        assert result == "default_value"

    def test_get_setting_deeply_nested(self):
        """get_setting() should handle deeply nested keys."""
        from app.core.app_settings import get_setting

        result = get_setting("ollama.options.temperature")
        assert result == 0.2


class TestSetSetting:
    """Tests for set_setting()."""

    def test_set_setting_updates_value(self):
        """set_setting() should update existing value."""
        from app.core.app_settings import set_setting, get_setting, reset_settings

        reset_settings()
        set_setting("ui.language", "en")
        assert get_setting("ui.language") == "en"

    def test_set_setting_creates_nested(self):
        """set_setting() should create nested dicts if needed."""
        from app.core.app_settings import set_setting, get_setting, reset_settings

        reset_settings()
        set_setting("custom.new.key", "value")
        assert get_setting("custom.new.key") == "value"


class TestUIHelpers:
    """Tests for UI-specific helper functions."""

    def test_get_ui_language(self):
        """get_ui_language() should return language code."""
        from app.core.app_settings import get_ui_language

        result = get_ui_language()
        assert result in ("ru", "en")

    def test_set_ui_language(self):
        """set_ui_language() should save language."""
        from app.core.app_settings import set_ui_language, get_ui_language, reset_settings

        reset_settings()
        set_ui_language("en")
        assert get_ui_language() == "en"

    def test_get_theme(self):
        """get_theme() should return theme name."""
        from app.core.app_settings import get_theme

        result = get_theme()
        assert result in ("dark", "light")

    def test_set_theme(self):
        """set_theme() should save theme."""
        from app.core.app_settings import set_theme, get_theme, reset_settings

        reset_settings()
        set_theme("light")
        assert get_theme() == "light"


class TestResetSettings:
    """Tests for reset_settings()."""

    def test_reset_settings_restores_defaults(self):
        """reset_settings() should restore default values."""
        from app.core.app_settings import reset_settings, get_setting

        reset_settings()
        assert get_setting("ui.language") == "ru"
        assert get_setting("ui.theme") == "dark"


class TestQSettingsLike:
    """Tests for QSettingsLike compatibility wrapper."""

    def test_qsettings_like_created(self):
        """QSettingsLike should be instantiable."""
        from app.core.app_settings import QSettingsLike

        settings = QSettingsLike()
        assert settings is not None

    def test_qsettings_like_value(self):
        """QSettingsLike.value() should return setting value."""
        from app.core.app_settings import QSettingsLike, reset_settings

        reset_settings()
        qs = QSettingsLike()
        result = qs.value("ui.language", "ru")
        assert result == "ru"

    def test_qsettings_like_set_value(self):
        """QSettingsLike.setValue() should save setting."""
        from app.core.app_settings import QSettingsLike, reset_settings, get_setting

        reset_settings()
        qs = QSettingsLike()
        qs.setValue("ui.language", "en")
        assert get_setting("ui.language") == "en"

    def test_qsettings_like_all_keys(self):
        """QSettingsLike.allKeys() should return key list."""
        from app.core.app_settings import QSettingsLike, reset_settings

        reset_settings()
        qs = QSettingsLike()
        keys = qs.allKeys()
        assert isinstance(keys, list)
        assert "ui.language" in keys
        assert "ui.theme" in keys


class TestDefaultSettings:
    """Tests for DEFAULT_SETTINGS structure."""

    def test_default_settings_has_ui(self):
        """DEFAULT_SETTINGS should have 'ui' section."""
        from app.core.app_settings import DEFAULT_SETTINGS

        assert "ui" in DEFAULT_SETTINGS

    def test_default_settings_has_ollama(self):
        """DEFAULT_SETTINGS should have 'ollama' section."""
        from app.core.app_settings import DEFAULT_SETTINGS

        assert "ollama" in DEFAULT_SETTINGS

    def test_default_settings_has_app(self):
        """DEFAULT_SETTINGS should have 'app' section."""
        from app.core.app_settings import DEFAULT_SETTINGS

        assert "app" in DEFAULT_SETTINGS

    def test_default_ui_language(self):
        """Default UI language should be 'ru'."""
        from app.core.app_settings import DEFAULT_SETTINGS

        assert DEFAULT_SETTINGS["ui"]["language"] == "ru"

    def test_default_ollama_model(self):
        """Default Ollama model should be set."""
        from app.core.app_settings import DEFAULT_SETTINGS

        assert "model" in DEFAULT_SETTINGS["ollama"]
