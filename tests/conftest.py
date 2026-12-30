"""Pytest configuration for BLACK AI DEV TEAM tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure the app package is importable in tests.
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def app_root() -> Path:
    """Return the project root directory."""
    return PROJECT_ROOT.parent


@pytest.fixture
def temp_data_dir(tmp_path: Path) -> Path:
    """Create a temporary data directory for testing."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "translations").mkdir()
    (data_dir / "chat_sessions").mkdir()
    return data_dir
