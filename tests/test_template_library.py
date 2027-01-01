"""Unit tests for TemplateLibrary."""
import pytest
from pathlib import Path
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from app.ui.pages.template_library_page import TemplateLibrary, TEMPLATES


@pytest.fixture
def app():
    if QApplication.instance() is None:
        app = QApplication([])
    return QApplication.instance()


@pytest.fixture
def template_lib(app):
    return TemplateLibrary()


class TestTemplateLibrary:
    def test_initializes(self, template_lib):
        assert template_lib.template_list is not None
        assert template_lib.search_input is not None
        assert template_lib.preview_text is not None
        assert template_lib.create_btn is not None

    def test_populates_templates(self, template_lib):
        """Template list should be populated on init."""
        assert template_lib.template_list.count() == len(TEMPLATES)

    def test_template_names(self, template_lib):
        """get_template_names should return all template names."""
        names = template_lib.get_template_names()
        assert len(names) == len(TEMPLATES)
        assert "Python CLI" in names
        assert "FastAPI Web App" in names

    def test_get_templates(self, template_lib):
        """get_templates should return all templates."""
        templates = template_lib.get_templates()
        assert len(templates) == len(TEMPLATES)
        assert "Python CLI" in templates
        assert "files" in templates["Python CLI"]

    def test_template_has_files(self, template_lib):
        """Each template should have files defined."""
        for name, template in TEMPLATES.items():
            assert "files" in template
            assert len(template["files"]) > 0

    def test_filter_templates(self, template_lib):
        """Filter should hide non-matching templates."""
        template_lib._filter_templates("FastAPI")
        visible_count = 0
        for i in range(template_lib.template_list.count()):
            if not template_lib.template_list.item(i).isHidden():
                visible_count += 1
        assert visible_count == 1

    def test_create_btn_disabled_initially(self, template_lib):
        """Create button should be disabled until template is selected."""
        assert template_lib.create_btn.isEnabled() is False

    def test_create_btn_enabled_after_selection(self, template_lib):
        """Create button should be enabled after template selection."""
        # Simulate selection
        item = template_lib.template_list.item(0)
        template_lib.template_list.setCurrentItem(item)
        template_lib._on_template_selected()
        assert template_lib.create_btn.isEnabled() is True

    def test_show_template_preview(self, template_lib):
        """Preview should show template details."""
        template_lib._show_template_preview("Python CLI")
        html = template_lib.preview_text.toHtml()
        assert "Python CLI" in html
        assert "main.py" in html


class TestTemplates:
    def test_python_cli_template(self):
        """Python CLI template should have main.py and utils.py."""
        cli = TEMPLATES["Python CLI"]
        assert "main.py" in cli["files"]
        assert "utils.py" in cli["files"]
        assert "README.md" in cli["files"]

    def test_fastapi_template(self):
        """FastAPI template should have main.py with routes."""
        fastapi = TEMPLATES["FastAPI Web App"]
        assert "main.py" in fastapi["files"]
        content = fastapi["files"]["main.py"]
        assert "FastAPI" in content
        assert "@app.get" in content

    def test_pyside6_template(self):
        """PySide6 template should have QMainWindow."""
        pyside = TEMPLATES["PySide6 Desktop App"]
        assert "main.py" in pyside["files"]
        content = pyside["files"]["main.py"]
        assert "QMainWindow" in content
        assert "PySide6" in content
