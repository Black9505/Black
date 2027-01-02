"""Tests for DashboardPage Recent Projects feature."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

# Ensure app is importable
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
from ui.pages.dashboard_page import DashboardPage


@pytest.fixture
def app(qtbot):
    """Create QApplication instance."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


@pytest.fixture
def dashboard_page(qtbot, app):
    """Create a DashboardPage instance for testing."""
    lang_mgr = MagicMock()
    lang_mgr.get.side_effect = lambda key, default: default
    page = DashboardPage(language_manager=lang_mgr, app_root=Path("."))
    qtbot.addWidget(page)
    return page


def test_dashboard_has_recent_projects_section(dashboard_page):
    """Test that DashboardPage has recent projects list widget."""
    assert hasattr(dashboard_page, "recent_list")
    assert dashboard_page.recent_list is not None


def test_dashboard_recent_list_empty_initially(dashboard_page):
    """Test that recent projects list is empty initially."""
    assert dashboard_page.recent_list.count() == 0


def test_dashboard_add_recent_project(dashboard_page):
    """Test adding a project to recent list."""
    test_path = "D:\\Projects\\TestProject"
    dashboard_page.add_recent_project(test_path)

    assert dashboard_page.recent_list.count() == 1
    item = dashboard_page.recent_list.item(0)
    assert item.data(Qt.UserRole) == test_path
    assert test_path in item.text()


def test_dashboard_add_multiple_projects(dashboard_page):
    """Test adding multiple projects."""
    paths = [
        "D:\\Projects\\ProjectA",
        "D:\\Projects\\ProjectB",
        "D:\\Projects\\ProjectC",
    ]
    for p in paths:
        dashboard_page.add_recent_project(p)

    assert dashboard_page.recent_list.count() == 3
    # Most recent should be at top
    assert dashboard_page.recent_list.item(0).data(Qt.UserRole) == paths[2]


def test_dashboard_recent_projects_limit(dashboard_page):
    """Test that recent projects list is limited to 10 items."""
    for i in range(15):
        dashboard_page.add_recent_project(f"D:\\Projects\\Project{i}")

    assert dashboard_page.recent_list.count() == 10


def test_dashboard_get_recent_projects(dashboard_page):
    """Test retrieving recent projects list."""
    paths = ["D:\\Projects\\Test1", "D:\\Projects\\Test2"]
    for p in paths:
        dashboard_page.add_recent_project(p)

    recent = dashboard_page.get_recent_projects()
    assert len(recent) == 2
    assert recent[0][0] == paths[1]  # Most recent first


def test_dashboard_clear_recent_projects(dashboard_page):
    """Test clearing all recent projects."""
    dashboard_page.add_recent_project("D:\\Projects\\Test")
    assert dashboard_page.recent_list.count() == 1

    dashboard_page.clear_recent_projects()
    assert dashboard_page.recent_list.count() == 0


def test_dashboard_open_recent_signal(dashboard_page, qtbot):
    """Test that opening a recent project emits signal."""
    test_path = "D:\\Projects\\TestProject"
    dashboard_page.add_recent_project(test_path)
    
    # Select the item to enable the button
    dashboard_page.recent_list.setCurrentRow(0)

    # Use pytest-qt waitSignal with proper syntax
    blocker = qtbot.waitSignal(dashboard_page.recent_project_opened, timeout=1000)
    qtbot.mouseClick(dashboard_page.open_recent_btn, Qt.LeftButton)
    
    # pytest-qt 4.x uses triggered attribute
    assert blocker.signal_triggered


def test_dashboard_add_recent_signal(dashboard_page, qtbot):
    """Test that adding a recent project via signal works."""
    blocker = qtbot.waitSignal(dashboard_page.recent_project_added, timeout=1000)
    dashboard_page.recent_project_added.emit("D:\\Projects\\NewProject")
    assert blocker.signal_triggered


def test_dashboard_clear_recent_signal(dashboard_page, qtbot):
    """Test that clearing recent projects works."""
    dashboard_page.add_recent_project("D:\\Projects\\Test")
    assert dashboard_page.recent_list.count() == 1
    
    qtbot.mouseClick(dashboard_page.clear_recent_btn, Qt.LeftButton)
    assert dashboard_page.recent_list.count() == 0


def test_dashboard_open_button_disabled_when_no_selection(dashboard_page):
    """Test that open button is disabled when no item is selected."""
    assert not dashboard_page.open_recent_btn.isEnabled()


def test_dashboard_open_button_enabled_when_selection(dashboard_page):
    """Test that open button is enabled when an item is selected."""
    dashboard_page.add_recent_project("D:\\Projects\\Test")
    # Select the item to trigger the signal
    dashboard_page.recent_list.setCurrentRow(0)
    assert dashboard_page.open_recent_btn.isEnabled()


def test_dashboard_duplicate_project_moved_to_top(dashboard_page):
    """Test that adding a duplicate project moves it to top instead of duplicating."""
    test_path = "D:\\Projects\\TestProject"
    dashboard_page.add_recent_project(test_path)
    dashboard_page.add_recent_project("D:\\Projects\\OtherProject")
    dashboard_page.add_recent_project(test_path)  # Add again

    assert dashboard_page.recent_list.count() == 2
    assert dashboard_page.recent_list.item(0).data(Qt.UserRole) == test_path
