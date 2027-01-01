"""Unit tests for GitBranchManager."""
import pytest
from pathlib import Path
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from app.ui.pages.git_branch_manager_page import GitBranchManager, GitWorker


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def git_manager(app, tmp_path):
    with patch.object(GitBranchManager, '_refresh_branches'):
        manager = GitBranchManager()
        manager._repo_path = str(tmp_path)
        manager._current_branch = "main"
        manager._branches = ["main", "develop", "feature/test"]
        yield manager


class TestGitBranchManager:
    def test_initializes(self, git_manager):
        assert git_manager.repo_path_input is not None
        assert git_manager.branch_selector is not None
        assert git_manager.branch_list is not None
        assert git_manager.git_output is not None
        assert git_manager.status_label is not None
        assert git_manager.new_branch_input is not None

    def test_get_current_branch(self, git_manager):
        """get_current_branch should return current branch."""
        assert git_manager.get_current_branch() == "main"

    def test_get_branches(self, git_manager):
        """get_branches should return list of branches."""
        branches = git_manager.get_branches()
        assert isinstance(branches, list)
        assert "main" in branches

    def test_get_repo_path(self, git_manager):
        """get_repo_path should return repository path."""
        assert git_manager.get_repo_path() == git_manager._repo_path

    def test_get_selected_branch_no_selection(self, git_manager):
        """_get_selected_branch should return None when nothing selected."""
        git_manager.branch_list.clear()
        assert git_manager._get_selected_branch() is None

    def test_get_selected_branch_with_selection(self, git_manager):
        """_get_selected_branch should return branch name when selected."""
        from PySide6.QtWidgets import QListWidgetItem
        item = QListWidgetItem("test-branch")
        git_manager.branch_list.addItem(item)
        git_manager.branch_list.setCurrentItem(item)
        result = git_manager._get_selected_branch()
        assert result == "test-branch"


class TestGitWorker:
    def test_worker_initializes(self):
        """Worker should initialize with default cwd."""
        worker = GitWorker("git status")
        assert worker.command == "git status"
        assert worker.cwd is not None

    def test_worker_with_custom_cwd(self, tmp_path):
        """Worker should use custom cwd."""
        worker = GitWorker("git status", cwd=str(tmp_path))
        assert worker.cwd == str(tmp_path)