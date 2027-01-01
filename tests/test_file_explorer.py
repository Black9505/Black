"""Unit tests for FileExplorerPage."""
import pytest
from pathlib import Path
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication
from app.ui.pages.file_explorer_page import FileExplorerPage, PythonHighlighter


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def explorer(app, tmp_path):
    lm = Mock()
    lm.get = Mock(side_effect=lambda k, d: d)
    ps = Mock()
    proj_path = str(tmp_path / "test_proj")
    (tmp_path / "test_proj").mkdir(exist_ok=True)
    ps.list_projects = Mock(return_value=[{"name": "test_proj", "path": proj_path}])
    return FileExplorerPage(language_manager=lm, project_service=ps)


@pytest.fixture
def sample_project(tmp_path):
    proj = tmp_path / "sample_proj"
    proj.mkdir()
    (proj / "main.py").write_text("test code", encoding="utf-8")
    return proj

class TestFileExplorerPage:
    def test_initializes(self, explorer):
        assert explorer.file_tree is not None
        assert explorer.search_input is not None
        assert explorer.preview_text is not None

    def test_load_projects(self, explorer):
        explorer.load_projects()
        assert explorer.project_selector.count() == 1

    def test_populate_tree(self, explorer, sample_project):
        explorer._populate_tree(str(sample_project))
        top = explorer.file_tree.topLevelItem(0)
        assert top is not None

    def test_show_file_preview(self, explorer, sample_project):
        main_py = sample_project / "main.py"
        explorer._show_file_preview(str(main_py))
        assert "test" in explorer.preview_text.toPlainText()

    def test_filter_tree(self, explorer, sample_project):
        explorer._populate_tree(str(sample_project))
        explorer._filter_tree("main")

    def test_expand_collapse(self, explorer, sample_project):
        explorer._populate_tree(str(sample_project))
        explorer._expand_all()
        explorer._collapse_all()

    def test_get_selected_project_name(self, explorer):
        explorer.load_projects()
        assert explorer.get_selected_project_name() == "test_proj"

    def test_get_selected_file_path_no_selection(self, explorer):
        assert explorer.get_selected_file_path() is None


class TestPythonHighlighter:
    def test_highlights_keywords(self, app):
        from PySide6.QtGui import QTextDocument
        doc = QTextDocument()
        hl = PythonHighlighter(doc)
        hl.highlightBlock("def hello():")
        del hl

    def test_highlights_comments(self, app):
        from PySide6.QtGui import QTextDocument
        doc = QTextDocument()
        hl = PythonHighlighter(doc)
        hl.highlightBlock("# comment")
        del hl
