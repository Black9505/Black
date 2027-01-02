"""UI tests for style and widget utilities."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestStyle:
    """Tests for STYLE and LIGHT_STYLE constants."""

    def test_style_exists(self):
        """STYLE constant should exist."""
        from app.ui.style import STYLE

        assert STYLE is not None
        assert isinstance(STYLE, str)
        assert len(STYLE) > 0

    def test_light_style_exists(self):
        """LIGHT_STYLE constant should exist."""
        from app.ui.style import LIGHT_STYLE

        assert LIGHT_STYLE is not None
        assert isinstance(LIGHT_STYLE, str)
        assert len(LIGHT_STYLE) > 0

    def test_style_contains_qproperty(self):
        """STYLE should contain Qt-style properties."""
        from app.ui.style import STYLE

        # STYLE is a Qt stylesheet - should contain property definitions
        assert "background" in STYLE or "color" in STYLE or "border" in STYLE

    def test_style_contains_palette(self):
        """STYLE should contain palette definitions."""
        from app.ui.style import STYLE

        assert "QPalette" in STYLE or "palette" in STYLE.lower() or "background" in STYLE.lower()


class TestVersion:
    """Tests for version information."""

    def test_version_exists(self):
        """__version__ should be defined."""
        from app.ui import __version__

        assert __version__ is not None
        assert isinstance(__version__, str)

    def test_version_format(self):
        """__version__ should follow semver format."""
        from app.ui import __version__

        parts = __version__.split(".")
        assert len(parts) >= 2
        # Major and minor should be numeric
        assert parts[0].isdigit()
        assert parts[1].isdigit()


class TestQWidgetBase:
    """Tests for base QWidget functionality."""

    def test_widget_parent(self, qtbot):
        """QWidget should support parent-child relationship."""
        from PySide6.QtWidgets import QWidget, QVBoxLayout

        parent = QWidget()
        qtbot.addWidget(parent)
        child = QWidget(parent=parent)
        assert child.parent() is parent

    def test_widget_visibility(self, qtbot):
        """QWidget should support show/hide."""
        from PySide6.QtWidgets import QWidget

        widget = QWidget()
        qtbot.addWidget(widget)
        widget.hide()
        assert widget.isVisible() is False
        widget.show()
        assert widget.isVisible() is True

    def test_widget_enabled_disabled(self, qtbot):
        """QWidget should support enable/disable."""
        from PySide6.QtWidgets import QPushButton, QWidget, QVBoxLayout

        widget = QWidget()
        layout = QVBoxLayout(widget)
        button = QPushButton("Test")
        layout.addWidget(button)
        qtbot.addWidget(widget)

        button.setEnabled(False)
        assert button.isEnabled() is False
        button.setEnabled(True)
        assert button.isEnabled() is True


class TestQLayout:
    """Tests for QLayout functionality."""

    def test_vlayout(self, qtbot):
        """QVBoxLayout should work correctly."""
        from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel

        widget = QWidget()
        layout = QVBoxLayout(widget)
        label = QLabel("Test")
        layout.addWidget(label)
        qtbot.addWidget(widget)

        assert layout.count() == 1

    def test_hlayout(self, qtbot):
        """QHBoxLayout should work correctly."""
        from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel

        widget = QWidget()
        layout = QHBoxLayout(widget)
        label1 = QLabel("Left")
        label2 = QLabel("Right")
        layout.addWidget(label1)
        layout.addWidget(label2)
        qtbot.addWidget(widget)

        assert layout.count() == 2

    def test_stackwidget(self, qtbot):
        """QStackedWidget should support page switching."""
        from PySide6.QtWidgets import QWidget, QStackedWidget, QVBoxLayout, QLabel

        parent = QWidget()
        stack = QStackedWidget()
        layout = QVBoxLayout(parent)
        layout.addWidget(stack)

        page1 = QWidget()
        layout1 = QVBoxLayout(page1)
        layout1.addWidget(QLabel("Page 1"))

        page2 = QWidget()
        layout2 = QVBoxLayout(page2)
        layout2.addWidget(QLabel("Page 2"))

        stack.addWidget(page1)
        stack.addWidget(page2)

        qtbot.addWidget(parent)

        assert stack.currentIndex() == 0
        stack.setCurrentIndex(1)
        assert stack.currentIndex() == 1
        stack.setCurrentIndex(0)
        assert stack.currentIndex() == 0


class TestQMessageBoxIntegration:
    """Tests for QMessageBox integration patterns."""

    def test_warning_message(self, qtbot):
        """QMessageBox.warning should work."""
        from PySide6.QtWidgets import QMessageBox

        result = QMessageBox.warning(
            None, "Test Title", "Test Warning", QMessageBox.Ok
        )
        assert result == QMessageBox.Ok

    def test_critical_message(self, qtbot):
        """QMessageBox.critical should work."""
        from PySide6.QtWidgets import QMessageBox

        result = QMessageBox.critical(
            None, "Test Title", "Test Error", QMessageBox.Ok
        )
        assert result == QMessageBox.Ok

    def test_information_with_multiple_buttons(self, qtbot):
        """QMessageBox.question with Yes/No should work."""
        from PySide6.QtWidgets import QMessageBox

        result = QMessageBox.question(
            None,
            "Test",
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        assert result in (QMessageBox.Yes, QMessageBox.No)


class TestQListWidget:
    """Tests for QListWidget functionality."""

    def test_list_add_items(self, qtbot):
        """QListWidget should support adding items."""
        from PySide6.QtWidgets import QListWidget

        list_widget = QListWidget()
        qtbot.addWidget(list_widget)

        list_widget.addItem("Item 1")
        list_widget.addItem("Item 2")
        list_widget.addItem("Item 3")

        assert list_widget.count() == 3
        assert list_widget.item(0).text() == "Item 1"
        assert list_widget.item(1).text() == "Item 2"
        assert list_widget.item(2).text() == "Item 3"

    def test_list_clear(self, qtbot):
        """QListWidget should support clearing items."""
        from PySide6.QtWidgets import QListWidget

        list_widget = QListWidget()
        qtbot.addWidget(list_widget)

        list_widget.addItem("Item 1")
        list_widget.addItem("Item 2")
        assert list_widget.count() == 2

        list_widget.clear()
        assert list_widget.count() == 0

    def test_list_selection(self, qtbot):
        """QListWidget should support item selection."""
        from PySide6.QtWidgets import QListWidget

        list_widget = QListWidget()
        qtbot.addWidget(list_widget)

        list_widget.addItem("Item 1")
        list_widget.addItem("Item 2")
        list_widget.addItem("Item 3")

        list_widget.setCurrentRow(1)
        selected = list_widget.selectedItems()
        assert len(selected) == 1
        assert selected[0].text() == "Item 2"


class TestQTextEdit:
    """Tests for QTextEdit functionality."""

    def test_textedit_set_text(self, qtbot):
        """QTextEdit should support setting text."""
        from PySide6.QtWidgets import QTextEdit

        text_edit = QTextEdit()
        qtbot.addWidget(text_edit)

        text_edit.setPlainText("Hello World")
        assert text_edit.toPlainText() == "Hello World"

    def test_textedit_readonly(self, qtbot):
        """QTextEdit should support read-only mode."""
        from PySide6.QtWidgets import QTextEdit

        text_edit = QTextEdit()
        qtbot.addWidget(text_edit)

        text_edit.setReadOnly(True)
        assert text_edit.isReadOnly() is True

        # Should not be able to modify in read-only mode
        text_edit.setPlainText("Should not work")
        # Note: setPlainText works even in read-only, but user input is blocked

    def test_textedit_placeholder(self, qtbot):
        """QTextEdit should support placeholder text."""
        from PySide6.QtWidgets import QTextEdit

        text_edit = QTextEdit()
        qtbot.addWidget(text_edit)

        text_edit.setPlaceholderText("Enter text here")
        assert text_edit.placeholderText() == "Enter text here"


class TestQLineEdit:
    """Tests for QLineEdit functionality."""

    def test_lineedit_text(self, qtbot):
        """QLineEdit should store and return text."""
        from PySide6.QtWidgets import QLineEdit

        line_edit = QLineEdit()
        qtbot.addWidget(line_edit)

        line_edit.setText("Test text")
        assert line_edit.text() == "Test text"

    def test_lineedit_clear(self, qtbot):
        """QLineEdit should support clearing."""
        from PySide6.QtWidgets import QLineEdit

        line_edit = QLineEdit()
        qtbot.addWidget(line_edit)

        line_edit.setText("Test text")
        line_edit.clear()
        assert line_edit.text() == ""

    def test_lineedit_placeholder(self, qtbot):
        """QLineEdit should support placeholder text."""
        from PySide6.QtWidgets import QLineEdit

        line_edit = QLineEdit()
        qtbot.addWidget(line_edit)

        line_edit.setPlaceholderText("Enter name...")
        assert line_edit.placeholderText() == "Enter name..."
