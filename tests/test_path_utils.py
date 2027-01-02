"""Tests for centralized path and environment utilities."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestFrozenDetection:
    """Tests for frozen/development detection."""

    def test_is_frozen_returns_bool(self):
        """is_frozen() should return a boolean."""
        from app.core._path_utils import is_frozen

        result = is_frozen()
        assert isinstance(result, bool)

    def test_is_frozen_is_false_in_dev(self):
        """is_frozen() should be False in development mode."""
        from app.core._path_utils import is_frozen

        assert is_frozen() is False

    def test_is_frozen_is_false_when_not_frozen(self):
        """_IS_FROZEN constant should match is_frozen()."""
        from app.core._path_utils import _IS_FROZEN, is_frozen

        assert _IS_FROZEN == is_frozen()


class TestAppRoot:
    """Tests for APP_ROOT resolution."""

    def test_app_root_is_path(self):
        """APP_ROOT should be a Path instance."""
        from app.core._path_utils import APP_ROOT

        assert isinstance(APP_ROOT, Path)

    def test_app_root_is_absolute(self):
        """APP_ROOT should be an absolute path."""
        from app.core._path_utils import APP_ROOT

        assert APP_ROOT.is_absolute()

    def test_app_root_is_project_root(self):
        """APP_ROOT should point to the project root directory."""
        from app.core._path_utils import APP_ROOT

        # Should contain pyproject.toml
        assert (APP_ROOT / "pyproject.toml").exists()

    def test_get_app_root_returns_same_as_APP_ROOT(self):
        """get_app_root() should return the same path as APP_ROOT."""
        from app.core._path_utils import APP_ROOT, get_app_root

        assert get_app_root() == APP_ROOT


class TestStandardDirectories:
    """Tests for standard directory paths."""

    def test_data_dir_is_path(self):
        """DATA_DIR should be a Path instance."""
        from app.core._path_utils import DATA_DIR

        assert isinstance(DATA_DIR, Path)

    def test_projects_dir_is_path(self):
        """PROJECTS_DIR should be a Path instance."""
        from app.core._path_utils import PROJECTS_DIR

        assert isinstance(PROJECTS_DIR, Path)

    def test_data_dir_under_app_root(self):
        """DATA_DIR should be under APP_ROOT."""
        from app.core._path_utils import APP_ROOT, DATA_DIR

        assert DATA_DIR == APP_ROOT / "data"

    def test_projects_dir_under_app_root(self):
        """PROJECTS_DIR should be under APP_ROOT."""
        from app.core._path_utils import APP_ROOT, PROJECTS_DIR

        assert PROJECTS_DIR == APP_ROOT / "projects"

    def test_backups_dir_under_data(self):
        """BACKUPS_DIR should be under DATA_DIR."""
        from app.core._path_utils import DATA_DIR, BACKUPS_DIR

        assert BACKUPS_DIR == DATA_DIR / "backups"

    def test_translations_dir_under_data(self):
        """TRANSLATIONS_DIR should be under DATA_DIR."""
        from app.core._path_utils import DATA_DIR, TRANSLATIONS_DIR

        assert TRANSLATIONS_DIR == DATA_DIR / "translations"

    def test_chat_sessions_dir_under_data(self):
        """CHAT_SESSIONS_DIR should be under DATA_DIR."""
        from app.core._path_utils import DATA_DIR, CHAT_SESSIONS_DIR

        assert CHAT_SESSIONS_DIR == DATA_DIR / "chat_sessions"


class TestPathHelpers:
    """Tests for path helper functions."""

    def test_app_resource_returns_path(self):
        """app_resource() should return a Path."""
        from app.core._path_utils import app_resource

        result = app_resource("data/translations")
        assert isinstance(result, Path)

    def test_app_resource_concatenates_correctly(self):
        """app_resource() should concatenate with APP_ROOT."""
        from app.core._path_utils import APP_ROOT, app_resource

        result = app_resource("data")
        assert result == APP_ROOT / "data"

    def test_resource_path_is_alias(self):
        """resource_path() should be an alias for app_resource()."""
        from app.core._path_utils import app_resource, resource_path

        assert app_resource("test") == resource_path("test")

    def test_get_data_dir(self):
        """get_data_dir() should return DATA_DIR."""
        from app.core._path_utils import DATA_DIR, get_data_dir

        assert get_data_dir() == DATA_DIR

    def test_get_projects_dir(self):
        """get_projects_dir() should return PROJECTS_DIR."""
        from app.core._path_utils import PROJECTS_DIR, get_projects_dir

        assert get_projects_dir() == PROJECTS_DIR


class TestPathSafety:
    """Tests for path safety utilities."""

    def test_is_link_returns_bool(self):
        """_is_link() should return a boolean."""
        from app.core._path_utils import _is_link

        test_path = Path(__file__)
        result = _is_link(test_path)
        assert isinstance(result, bool)

    def test_is_link_false_for_regular_file(self):
        """_is_link() should return False for regular files."""
        from app.core._path_utils import _is_link

        test_path = Path(__file__)
        assert _is_link(test_path) is False

    def test_assert_not_link_no_error_for_regular_file(self):
        """_assert_not_link() should not raise for regular files."""
        from app.core._path_utils import _assert_not_link

        test_path = Path(__file__)
        # Should not raise
        _assert_not_link(test_path)

    def test_assert_not_link_raises_for_symlink(self, tmp_path):
        """_assert_not_link() should raise for symlinks."""
        import os
        from app.core._path_utils import _assert_not_link

        target = tmp_path / "target"
        target.touch()
        link = tmp_path / "link"

        try:
            os.symlink(str(target), str(link))
            with pytest.raises(ValueError, match="Symlink or junction"):
                _assert_not_link(link)
        except OSError:
            pytest.skip("Symlinks not supported without admin privileges")


class TestEnsureDirs:
    """Tests for ensure_dirs() function."""

    def test_ensure_dirs_creates_directories(self, tmp_path):
        """ensure_dirs() should create all standard directories."""
        from app.core._path_utils import APP_ROOT

        # ensure_dirs uses the global APP_ROOT, not tmp_path
        # This test verifies the function doesn't raise
        from app.core._path_utils import ensure_dirs

        ensure_dirs()  # Should not raise


class TestSetupSysPath:
    """Tests for setup_sys_path() function."""

    def test_setup_sys_path_no_error(self):
        """setup_sys_path() should not raise in development mode."""
        from app.core._path_utils import setup_sys_path

        # Should not raise
        setup_sys_path()

    def test_setup_sys_path_adds_app_dir(self):
        """setup_sys_path() should add app/ to sys.path."""
        from app.core._path_utils import APP_ROOT, setup_sys_path

        setup_sys_path()
        app_dir = str(APP_ROOT / "app")
        assert app_dir in sys.path

    def test_setup_sys_path_adds_core_dir(self):
        """setup_sys_path() should add app/core/ to sys.path."""
        from app.core._path_utils import APP_ROOT, setup_sys_path

        setup_sys_path()
        core_dir = str(APP_ROOT / "app" / "core")
        assert core_dir in sys.path


class TestModuleExports:
    """Tests for module exports (__all__)."""

    def test_all_exports_are_available(self):
        """All exports in __all__ should be importable."""
        from app.core import _path_utils

        for name in _path_utils.__all__:
            assert hasattr(_path_utils, name), (
                f"Missing export: {name}"
            )

    def test_path_safety_exports(self):
        """Path safety functions should be exported."""
        from app.core._path_utils import _is_junction, _is_link, _assert_not_link

        assert callable(_is_junction)
        assert callable(_is_link)
        assert callable(_assert_not_link)
