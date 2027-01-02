"""Tests for Dashboard Project Status Indicator feature."""

import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from ui.pages.dashboard_page import DashboardPage


@pytest.fixture
def app(qtbot):
    """Create QApplication instance."""
    application = QApplication.instance()
    if application is None:
        application = QApplication(sys.argv)
    return application


@pytest.fixture
def dashboard_page(app):
    """Create a DashboardPage instance for testing."""
    from unittest.mock import MagicMock

    lang_mgr = MagicMock()
    lang_mgr.get.side_effect = lambda key, default: default
    page = DashboardPage(language_manager=lang_mgr, app_root=Path("."))
    return page


def test_status_indicator_exists(dashboard_page):
    """Test that status indicator widgets exist."""
    assert hasattr(dashboard_page, "test_status_label")
    assert hasattr(dashboard_page, "coverage_bar")
    assert hasattr(dashboard_page, "build_status_label")


def test_initial_test_status(dashboard_page):
    """Test initial test status is NOT RUN."""
    assert "NOT RUN" in dashboard_page.test_status_label.text()


def test_initial_coverage(dashboard_page):
    """Test initial coverage is 0."""
    assert dashboard_page.coverage_bar.value() == 0


def test_initial_build_status(dashboard_page):
    """Test initial build status is NOT BUILT."""
    assert "NOT BUILT" in dashboard_page.build_status_label.text()


def test_update_test_status_all_passed(dashboard_page):
    """Test updating test status to all passed."""
    dashboard_page.update_test_status(True, 42, 0)
    assert "ALL PASSED" in dashboard_page.test_status_label.text()
    assert "42" in dashboard_page.test_status_label.text()


def test_update_test_status_failed(dashboard_page):
    """Test updating test status with failures."""
    dashboard_page.update_test_status(38, 42, 4)
    assert "FAILED" in dashboard_page.test_status_label.text()
    assert "4/42" in dashboard_page.test_status_label.text()


def test_update_test_status_in_progress(dashboard_page):
    """Test updating test status to in progress."""
    dashboard_page.update_test_status(20, 42, 0)
    assert "IN PROGRESS" in dashboard_page.test_status_label.text()
    assert "20/42" in dashboard_page.test_status_label.text()


def test_update_coverage_low(dashboard_page):
    """Test updating coverage to low percentage."""
    dashboard_page.update_coverage(25)
    assert dashboard_page.coverage_bar.value() == 25


def test_update_coverage_medium(dashboard_page):
    """Test updating coverage to medium percentage."""
    dashboard_page.update_coverage(65)
    assert dashboard_page.coverage_bar.value() == 65


def test_update_coverage_high(dashboard_page):
    """Test updating coverage to high percentage."""
    dashboard_page.update_coverage(92)
    assert dashboard_page.coverage_bar.value() == 92


def test_update_coverage_clamped(dashboard_page):
    """Test coverage is clamped to 0-100 range."""
    dashboard_page.update_coverage(-10)
    assert dashboard_page.coverage_bar.value() == 0

    dashboard_page.update_coverage(150)
    assert dashboard_page.coverage_bar.value() == 100


def test_update_build_status_success(dashboard_page):
    """Test updating build status to success."""
    dashboard_page.update_build_status(True)
    assert "BUILT OK" in dashboard_page.build_status_label.text()


def test_update_build_status_failure(dashboard_page):
    """Test updating build status to failure."""
    dashboard_page.update_build_status(False)
    assert "BUILD FAILED" in dashboard_page.build_status_label.text()
