from PySide6.QtWidgets import (
    QTreeWidget, QTreeWidgetItem, QPlainTextEdit, QGroupBox,
    QVBoxLayout, QHBoxLayout, QWidget, QLineEdit, QPushButton,
    QMessageBox, QTabWidget, QSplitter, QHeaderView, QMenu,
    QApplication, QComboBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCharFormat, QFont, QColor, QTextCursor, QSyntaxHighlighter
import os


PY_KEYWORDS = {
    "def", "class", "return", "if", "else", "elif", "for", "while",
    "import", "from", "as", "try", "except", "finally", "with",
    "raise", "pass", "break", "continue", "lambda", "yield",
    "global", "nonlocal", "assert", "del", "in", "is", "not",
    "and", "or", "True", "False", "None", "async", "await"
}
PY_BUILTINS = {
    "print", "len", "range", "str", "int", "float", "list", "dict",
    "tuple", "set", "type", "isinstance", "enumerate", "zip", "map",
    "filter", "sorted", "reversed", "sum", "min", "max", "any", "all",
    "open", "input", "getattr", "setattr", "hasattr", "super",
    "property", "staticmethod", "classmethod"
}
PY_DECORATORS = {"staticmethod", "classmethod", "property", "abstractmethod"}


class PythonHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for Python code."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # Keyword format: bold, dark magenta
        self._keyword_fmt = QTextCharFormat()
        self._keyword_fmt.setForeground(QColor(127, 0, 85))
        self._keyword_fmt.setFontWeight(QFont.Bold)
        # Builtin format: dark blue
        self._builtin_fmt = QTextCharFormat()
        self._builtin_fmt.setForeground(QColor(42, 0, 255))
        # Decorator format: bold, dark blue
        self._decorator_fmt = QTextCharFormat()
        self._decorator_fmt.setForeground(QColor(0, 0, 127))
        self._decorator_fmt.setFontWeight(QFont.Bold)
        # String format: green
        self._string_fmt = QTextCharFormat()
        self._string_fmt.setForeground(QColor(0, 128, 0))
        # Comment format: green, italic
        self._comment_fmt = QTextCharFormat()
        self._comment_fmt.setForeground(QColor(0, 128, 0))
        self._comment_fmt.setFontItalic(True)
        # Number format: pink
        self._number_fmt = QTextCharFormat()
        self._number_fmt.setForeground(QColor(255, 0, 127))

    def highlightBlock(self, text):
        from re import compile
        kw_re = compile(r"\b(def|class|return|if|elif|else|for|while|import|from|as|try|except|finally|with|raise|pass|break|continue|lambda|yield|global|nonlocal|assert|del|in|is|not|and|or|True|False|None|async|await)\b")
        dec_re = compile(r"@(staticmethod|classmethod|property|abstractmethod)")
        for m in kw_re.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._keyword_fmt)
        for m in dec_re.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._decorator_fmt)
        self._hl_strings(text)
        self._hl_comments(text)

    def _hl_strings(self, text):
        i = 0
        q = chr(34)  # double quote
        while i < len(text):
            if text[i] == q:
                start = i
                i += 1
                while i < len(text) and text[i] != q:
                    if text[i] == chr(92):  # backslash escape
                        i += 1
                    i += 1
                if i < len(text):
                    i += 1  # skip closing quote
                self.setFormat(start, i - start, self._string_fmt)
            else:
                i += 1

    def _hl_comments(self, text):
        i = 0
        while i < len(text):
            if text[i] == chr(35):  # hash
                start = i
                while i < len(text) and text[i] != chr(10):
                    i += 1
                self.setFormat(start, i - start, self._comment_fmt)
            else:
                i += 1


class FileExplorerPage(QWidget):
    """File explorer with tree view, search, and code preview."""

    def __init__(self, language_manager=None, project_service=None, parent=None):
        super().__init__(parent)
        self._language_manager = language_manager
        self._project_service = project_service
        self._current_file_path = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # Project selector combo
        self.project_selector = QComboBox()
        self.project_selector.setObjectName("projectSelector")

        # Search box
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            self._language_manager.get("file_manager.search", "Search files...")
        )
        self.search_input.setObjectName("searchInput")

        # Button layout
        btn_layout = QHBoxLayout()
        expand_btn = QPushButton(
            self._language_manager.get("file_manager.expand_all", "Expand All")
        )
        expand_btn.setObjectName("expandBtn")
        collapse_btn = QPushButton(
            self._language_manager.get("file_manager.collapse_all", "Collapse All")
        )
        collapse_btn.setObjectName("collapseBtn")
        btn_layout.addWidget(expand_btn)
        btn_layout.addWidget(collapse_btn)
        btn_layout.addWidget(self.search_input)

        # File tree
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabel(
            self._language_manager.get("file_manager.project_files", "Project Files")
        )
        self.file_tree.setObjectName("fileTree")
        self.file_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_tree.itemDoubleClicked.connect(self._on_item_double_clicked)

        # Preview pane
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText(
            self._language_manager.get("file_manager.preview", "File preview will appear here")
        )
        self.preview_text.setObjectName("filePreview")

        # Splitter
        splitter = QSplitter()
        splitter.addWidget(self.file_tree)
        splitter.addWidget(self.preview_text)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        # Assemble
        layout.addWidget(self.project_selector)
        layout.addWidget(self.search_input)
        layout.addLayout(btn_layout)
        layout.addWidget(splitter)

        # Connections
        self.search_input.textChanged.connect(lambda t: self._filter_tree(t))
        expand_btn.clicked.connect(self._expand_all)
        collapse_btn.clicked.connect(self._collapse_all)

    def load_projects(self):
        """Load all projects into the tree view and selector."""
        self.project_selector.clear()
        self.file_tree.clear()
        projects = self._project_service.list_projects() if self._project_service else []
        for proj in projects:
            name = proj.get("name", str(proj))
            path = proj.get("path", "")
            self.project_selector.addItem(name)
            proj_item = QTreeWidgetItem(self.file_tree)
            proj_item.setText(0, name)
            proj_item.setData(0, 256, path)  # Store path as custom data
            proj_item.setExpanded(True)
            self._populate_tree_for_item(path, proj_item)
        self.file_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        # Select first project
        if self.file_tree.topLevelItemCount() > 0:
            self.file_tree.setCurrentItem(self.file_tree.topLevelItem(0))

    def _load_project_list(self):
        """Load project names into the selector combo box."""
        if self._project_service:
            projects = self._project_service.list_projects()
            for proj in projects:
                name = proj.get("name", str(proj))
                self.project_selector.addItem(name)

    def _populate_tree_for_item(self, dir_path, parent_item):
        """Recursively populate tree for a specific project item."""
        try:
            for item in sorted(os.listdir(dir_path)):
                full_path = os.path.join(dir_path, item)
                if os.path.isdir(full_path):
                    folder_item = QTreeWidgetItem(parent_item)
                    folder_item.setText(0, item + "/")
                    folder_item.setData(0, 256, full_path)
                    folder_item.setExpanded(False)
                    self._populate_tree_for_item(full_path, folder_item)
                else:
                    file_item = QTreeWidgetItem(parent_item)
                    file_item.setText(0, item)
                    file_item.setData(0, 256, full_path)
        except PermissionError:
            pass

    def _populate_tree(self, dir_path):
        """Populate the tree with files from a directory (used by tests)."""
        self.file_tree.clear()
        root_item = QTreeWidgetItem(self.file_tree)
        root_item.setText(0, os.path.basename(dir_path))
        root_item.setExpanded(True)
        try:
            for item in sorted(os.listdir(dir_path)):
                full_path = os.path.join(dir_path, item)
                if os.path.isdir(full_path):
                    folder_item = QTreeWidgetItem(root_item)
                    folder_item.setText(0, item + "/")
                    folder_item.setData(0, 256, full_path)
                    folder_item.setExpanded(False)
                    self._populate_tree_recursive(full_path, folder_item)
                else:
                    file_item = QTreeWidgetItem(root_item)
                    file_item.setText(0, item)
                    file_item.setData(0, 256, full_path)
        except PermissionError:
            pass

    def _populate_tree_recursive(self, dir_path, parent_item):
        """Recursively populate tree items."""
        try:
            for item in sorted(os.listdir(dir_path)):
                full_path = os.path.join(dir_path, item)
                if os.path.isdir(full_path):
                    folder_item = QTreeWidgetItem(parent_item)
                    folder_item.setText(0, item + "/")
                    folder_item.setData(0, 256, full_path)
                    folder_item.setExpanded(False)
                    self._populate_tree_recursive(full_path, folder_item)
                else:
                    file_item = QTreeWidgetItem(parent_item)
                    file_item.setText(0, item)
                    file_item.setData(0, 256, full_path)
        except PermissionError:
            pass

    def _on_item_double_clicked(self, item, column):
        """Show preview when a file is double-clicked."""
        file_path = item.data(0, 256)
        if file_path and os.path.isfile(file_path):
            self._show_file_preview(file_path)

    def _show_file_preview(self, file_path):
        """Display file content in the preview pane with syntax highlighting."""
        self._current_file_path = file_path
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read(8192)
            self.preview_text.setPlainText(content)
            hl = PythonHighlighter(self.preview_text.document())
        except Exception as e:
            self.preview_text.setPlainText(f"Error: {e}")

    def get_selected_file_path(self):
        """Return the file path of the currently selected item, or None."""
        items = self.file_tree.selectedItems()
        if items:
            return items[0].data(0, 256)
        return None

    def get_selected_project_name(self):
        """Return the name of the currently selected project, or None."""
        items = self.file_tree.selectedItems()
        if items:
            item = items[0]
            if item.parent() is None:
                return item.text(0)
        return None

    def _filter_tree(self, pattern):
        """Filter tree items based on search pattern."""
        if not pattern:
            if self.file_tree.topLevelItem(0):
                self.file_tree.topLevelItem(0).setExpanded(True)
            return
        pattern = pattern.lower()
        for i in range(self.file_tree.topLevelItemCount()):
            self._filter_item(self.file_tree.topLevelItem(i), pattern)

    def _filter_item(self, item, pattern):
        """Recursively filter tree items."""
        if not item:
            return False
        found = False
        for i in range(item.childCount()):
            child = item.child(i)
            if self._filter_item(child, pattern):
                found = True
        if not found:
            found = pattern in item.text(0).lower()
        item.setHidden(not found)
        if found and item.parent():
            item.parent().setExpanded(True)
        return found

    def _expand_all(self):
        """Expand all tree items."""
        for i in range(self.file_tree.topLevelItemCount()):
            self._expand_children(self.file_tree.topLevelItem(i))

    def _expand_children(self, item):
        """Recursively expand an item and its children."""
        if not item:
            return
        item.setExpanded(True)
        for i in range(item.childCount()):
            self._expand_children(item.child(i))

    def _collapse_all(self):
        """Collapse all tree items."""
        for i in range(self.file_tree.topLevelItemCount()):
            self.file_tree.topLevelItem(i).setExpanded(False)

    def _copy_code(self):
        """Copy file content to clipboard."""
        if self._current_file_path:
            try:
                with open(self._current_file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                cb = QApplication.clipboard()
                cb.setText(content)
            except Exception as e:
                QMessageBox.warning(
                    self,
                    self._language_manager.get("file_manager.error", "Error"),
                    self._language_manager.get("file_manager.copy_error", "Could not copy: {error}").format(error=e)
                )
