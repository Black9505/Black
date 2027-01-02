"""Template library page widget for creating projects from templates."""

import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


# Built-in project templates
TEMPLATES = {
    "Python CLI": {
        "description": "Starter CLI application with argparse",
        "files": {
            "main.py": '''"""Main entry point for the CLI application."""
import argparse
import sys


def parse_args():
    parser = argparse.ArgumentParser(description="My CLI Application")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose output")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.verbose:
        print("Running in verbose mode")
    print("Hello from my CLI application!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
''',
            "utils.py": '''"""Utility functions for the application."""


def format_output(data):
    """Format data for display."""
    if isinstance(data, dict):
        return "\\n".join(f"{k}: {v}" for k, v in data.items())
    return str(data)
''',
            "README.md": "# My CLI Application\n\nA starter Python CLI project.\n\n## Usage\n\n```bash\npython main.py --verbose\n```",
            "requirements.txt": "# No external dependencies required",
        },
    },
    "FastAPI Web App": {
        "description": "REST API with FastAPI and Pydantic",
        "files": {
            "main.py": '''"""FastAPI application entry point."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional

app = FastAPI(title="My API", version="1.0.0")


class Item(BaseModel):
    name: str
    description: Optional[str] = None
    price: float


items_db: List[Item] = []


@app.get("/")
async def root():
    return {"message": "Welcome to My API"}


@app.get("/items", response_model=List[Item])
async def list_items():
    return items_db


@app.post("/items", response_model=Item)
async def create_item(item: Item):
    items_db.append(item)
    return item


@app.delete("/items/{item_id}")
async def delete_item(item_id: int):
    if item_id >= len(items_db):
        raise HTTPException(status_code=404, detail="Item not found")
    return {"message": f"Item {item_id} deleted"}
''',
            "requirements.txt": "fastapi>=0.100.0\nuvicorn>=0.23.0\npydantic>=2.0.0",
            "README.md": "# My FastAPI App\n\nA REST API built with FastAPI.\n\n## Running\n\n```bash\nuvicorn main:app --reload\n```",
        },
    },
    "PySide6 Desktop App": {
        "description": "GUI application with PySide6 (Qt for Python)",
        "files": {
            "main.py": '''"""PySide6 desktop application entry point."""
import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("My Desktop App")
        self.setGeometry(100, 100, 400, 300)

        central = QWidget()
        layout = QVBoxLayout(central)
        label = QLabel("Hello from PySide6!")
        label.setStyleSheet("font-size: 16pt; font-weight: bold;")
        layout.addWidget(label)
        self.setCentralWidget(central)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
''',
            "requirements.txt": "PySide6>=6.6.0",
            "README.md": "# My Desktop App\n\nA PySide6 desktop application.\n\n## Running\n\n```bash\npython main.py\n```",
        },
    },
    "Unit Test Project": {
        "description": "Project skeleton with pytest configuration",
        "files": {
            "src/__init__.py": '',
            "src/main.py": '''"""Main module."""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b
''',
            "tests/__init__.py": '',
            "tests/test_main.py": '''"""Tests for the main module."""
import pytest
from src.main import add, subtract


def test_add():
    assert add(2, 3) == 5


def test_subtract():
    assert subtract(5, 3) == 2
''',
            "pytest.ini": "[pytest]\ntestpaths = tests\npython_files = test_*.py\n",
            "requirements.txt": "pytest>=7.0.0",
            "README.md": "# Test Project\n\nA project skeleton with pytest.\n\n## Running Tests\n\n```bash\npytest -v\n```",
        },
    },
    "Flask Web App": {
        "description": "Classic Flask web application",
        "files": {
            "app.py": '''"""Flask application entry point."""
from flask import Flask, jsonify, request

app = Flask(__name__)


@app.route("/")
def index():
    return jsonify({"message": "Welcome to Flask App"})


@app.route("/api/data", methods=["GET"])
def get_data():
    return jsonify({"data": [1, 2, 3]})


@app.route("/api/data", methods=["POST"])
def post_data():
    data = request.get_json()
    return jsonify({"received": data}), 201


if __name__ == "__main__":
    app.run(debug=True)
''',
            "requirements.txt": "flask>=2.3.0",
            "README.md": "# Flask App\n\nA classic Flask web application.\n\n## Running\n\n```bash\nflask run\n```",
        },
    },
}


class TemplateLibrary(QWidget):
    """Template library for creating new projects from predefined templates."""

    # Signal emitted when a project is created from template
    project_created = Signal(str)  # project_path

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._selected_template = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Title
        title = QLabel(self.language_manager.get("templates.manager", "Project Templates"))
        title.setObjectName("templateTitle")
        title.setStyleSheet("font-size: 14pt; font-weight: 700;")
        layout.addWidget(title)

        # Search bar
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.language_manager.get("templates.search", "Search templates..."))
        self.search_input.setObjectName("templateSearch")
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)

        # Splitter for template list and preview
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Template list
        self.template_list = QListWidget()
        self.template_list.setObjectName("templateList")
        self.template_list.itemSelectionChanged.connect(self._on_template_selected)
        self._populate_template_list()
        splitter.addWidget(self.template_list)

        # Preview panel
        preview_panel = QWidget()
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)

        preview_title = QLabel(self.language_manager.get("templates.preview", "Template Preview"))
        preview_title.setStyleSheet("font-weight: 600;")
        preview_layout.addWidget(preview_title)

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setObjectName("templatePreview")
        preview_layout.addWidget(self.preview_text)

        splitter.addWidget(preview_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)

        # Bottom buttons
        bottom_layout = QHBoxLayout()
        self.create_btn = QPushButton(self.language_manager.get("templates.create", "Create Project from Template"))
        self.create_btn.setObjectName("createProjectBtn")
        self.create_btn.setEnabled(False)
        self.create_btn.clicked.connect(self._create_project)
        bottom_layout.addWidget(self.create_btn)
        layout.addLayout(bottom_layout)

        # Search
        self.search_input.textChanged.connect(self._filter_templates)

    def _populate_template_list(self):
        """Populate the template list widget."""
        self.template_list.clear()
        for name in sorted(TEMPLATES.keys()):
            item = QListWidgetItem(name)
            item.setData(256, name)  # Store template name
            self.template_list.addItem(item)

    def _on_template_selected(self):
        """Handle template selection."""
        current = self.template_list.currentItem()
        if current:
            template_name = current.data(256)
            self._selected_template = template_name
            self._show_template_preview(template_name)
            self.create_btn.setEnabled(True)

    def _show_template_preview(self, template_name):
        """Show template details in the preview panel."""
        if template_name not in TEMPLATES:
            return

        template = TEMPLATES[template_name]
        files = template.get("files", {})
        description = template.get("description", "")

        html = f"""
        <h2>{template_name}</h2>
        <p style="color: #666;">{description}</p>
        <h3>Files included:</h3>
        <ul>
        """
        for filename in sorted(files.keys()):
            size = len(files[filename])
            html += f"<li><code>{filename}</code> ({size} bytes)</li>"
        html += "</ul>"

        self.preview_text.setHtml(html)

    def _filter_templates(self, pattern):
        """Filter templates by search pattern."""
        pattern = pattern.lower()
        for i in range(self.template_list.count()):
            item = self.template_list.item(i)
            item.setHidden(pattern not in item.text().lower())

    def _create_project(self):
        """Create a new project from the selected template."""
        if not self._selected_template:
            return

        template_name = self._selected_template
        template = TEMPLATES.get(template_name)
        if not template:
            return

        # Ask for project directory
        from PySide6.QtWidgets import QInputDialog
        dir_path = QFileDialog.getExistingDirectory(
            self, self.language_manager.get("templates.select_dir", "Select Project Directory")
        )
        if not dir_path:
            return

        # Ask for project name
        project_name, ok = QInputDialog.getText(
            self, "Project Name", self.language_manager.get("templates.project_name", "Enter project name:")
        )
        if not ok or not project_name:
            return

        project_dir = Path(dir_path) / project_name
        if project_dir.exists():
            QMessageBox.warning(
                self,
                self.language_manager.get("templates.error", "Error"),
                self.language_manager.get("templates.dir_exists", "Directory already exists: {path}").format(path=project_dir),
            )
            return

        try:
            project_dir.mkdir(parents=True, exist_ok=True)
            for filename, content in template["files"].items():
                file_path = project_dir / filename
                file_path.parent.mkdir(parents=True, exist_ok=True)
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(content)

            # Emit signal to notify main window
            self.project_created.emit(str(project_dir))

            QMessageBox.information(
                self,
                self.language_manager.get("templates.success", "Success"),
                self.language_manager.get("templates.project_created", "Project created at:\n{path}").format(path=project_dir),
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self.language_manager.get("templates.error", "Error"),
                self.language_manager.get("templates.failed_create", "Failed to create project:\n{error}").format(error=e),
            )

    def get_templates(self):
        """Return all available templates."""
        return dict(TEMPLATES)

    def get_template_names(self):
        """Return list of template names."""
        return list(TEMPLATES.keys())
