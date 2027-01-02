"""Environment manager page widget for managing Python virtual environments."""

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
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
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class EnvWorker(QThread):
    """Runs environment commands in a background thread."""

    output = Signal(str)
    finished = Signal(int)

    def __init__(self, command, cwd=None):
        super().__init__()
        self.command = command
        self.cwd = cwd or os.getcwd()

    def run(self):
        try:
            proc = subprocess.Popen(
                self.command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=self.cwd,
                encoding="utf-8",
                errors="replace",
            )
            for line in proc.stdout:
                self.output.emit(line)
            proc.wait()
            self.finished.emit(proc.returncode)
        except Exception as e:
            self.output.emit(f"Error: {e}\n")
            self.finished.emit(-1)


class EnvironmentManager(QWidget):
    """Manage Python virtual environments from the UI."""

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._current_venv = None
        self._venvs = []
        self._setup_ui()
        self._scan_for_venvs()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Title
        title = QLabel(self.language_manager.get("env.manager", "Environment Manager"))
        title.setObjectName("envTitle")
        title.setStyleSheet("font-size: 14pt; font-weight: 700;")
        layout.addWidget(title)

        # Top controls
        top_layout = QHBoxLayout()

        self.venv_selector = QComboBox()
        self.venv_selector.setObjectName("venvSelector")
        self.venv_selector.setEditable(True)
        self.venv_selector.setPlaceholderText(self.language_manager.get("env.virtual_env", "Virtual Environment:"))

        create_btn = QPushButton(self.language_manager.get("env.create_venv", "Create New Venv"))
        create_btn.setObjectName("createVenvBtn")
        create_btn.clicked.connect(self._create_venv)

        delete_btn = QPushButton(self.language_manager.get("env.delete_selected", "Delete Selected"))
        delete_btn.setObjectName("deleteVenvBtn")
        delete_btn.clicked.connect(self._delete_venv)

        top_layout.addWidget(QLabel(self.language_manager.get("env.virtual_env", "Virtual Environment:")))
        top_layout.addWidget(self.venv_selector, 1)
        top_layout.addWidget(create_btn)
        top_layout.addWidget(delete_btn)
        layout.addLayout(top_layout)

        # Status bar
        self.status_label = QLabel(self.language_manager.get("env.no_env_selected", "No environment selected"))
        self.status_label.setObjectName("envStatus")
        self.status_label.setStyleSheet("color: #666; font-style: italic;")
        layout.addWidget(self.status_label)

        # Tabs for different operations
        self.tabs = QTabWidget()

        # Packages tab
        packages_widget = self._create_packages_tab()
        self.tabs.addTab(packages_widget, self.language_manager.get("env.packages", "Packages"))

        # Info tab
        info_widget = self._create_info_tab()
        self.tabs.addTab(info_widget, self.language_manager.get("env.info", "Info"))

        # Console tab
        console_widget = self._create_console_tab()
        self.tabs.addTab(console_widget, self.language_manager.get("env.console", "Console"))

        layout.addWidget(self.tabs)

    def _create_packages_tab(self):
        """Create the packages management tab."""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Install section
        install_layout = QHBoxLayout()
        self.package_input = QLineEdit()
        self.package_input.setPlaceholderText(self.language_manager.get("env.package_name", "Package name (e.g., requests)"))
        install_btn = QPushButton(self.language_manager.get("env.install", "Install"))
        install_btn.setObjectName("installBtn")
        install_btn.clicked.connect(self._install_package)
        install_layout.addWidget(self.package_input)
        install_layout.addWidget(install_btn)
        layout.addLayout(install_layout)

        # Uninstall section
        uninstall_layout = QHBoxLayout()
        uninstall_btn = QPushButton(self.language_manager.get("env.uninstall", "Uninstall"))
        uninstall_btn.setObjectName("uninstallBtn")
        uninstall_btn.clicked.connect(self._uninstall_package)
        uninstall_layout.addWidget(self.package_input)
        uninstall_layout.addWidget(uninstall_btn)
        layout.addLayout(uninstall_layout)

        # Package list
        self.package_list = QListWidget()
        self.package_list.setObjectName("packageList")
        layout.addWidget(QLabel(self.language_manager.get("env.installed_packages", "Installed Packages:")))
        layout.addWidget(self.package_list)

        return widget

    def _create_info_tab(self):
        """Create the environment info tab."""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.python_version_label = QLabel(self.language_manager.get("env.python_not_selected", "Python: Not selected"))
        self.venv_path_label = QLabel(self.language_manager.get("env.venv_path_not_selected", "Venv Path: Not selected"))
        self.pip_path_label = QLabel(self.language_manager.get("env.pip_path_not_selected", "pip Path: Not selected"))
        self.sys_path_label = QLabel(self.language_manager.get("env.sys_path_not_selected", "System Path: Not selected"))

        for label in [self.python_version_label, self.venv_path_label, 
                      self.pip_path_label, self.sys_path_label]:
            label.setWordWrap(True)
            layout.addWidget(label)

        layout.addStretch()
        return widget

    def _create_console_tab(self):
        """Create the console output tab."""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.console_output = QTextEdit()
        self.console_output.setReadOnly(True)
        mono = QFont("Consolas", 9)
        if not mono.exactMatch():
            mono.setFamily("Consolas")
        self.console_output.setFont(mono)
        layout.addWidget(self.console_output)

        clear_btn = QPushButton(self.language_manager.get("env.clear_console", "Clear Console"))
        clear_btn.clicked.connect(self.console_output.clear)
        layout.addWidget(clear_btn)

        return widget

    def _scan_for_venvs(self):
        """Scan current directory and parent directories for virtual environments."""
        self._venvs = []
        
        # Check current directory
        for dir_path in [Path.cwd(), Path.cwd().parent, Path.cwd().parent.parent]:
            if dir_path.exists():
                for item in dir_path.iterdir():
                    if (item.is_dir() and (item / "pyvenv.cfg").exists() or 
                        (item / "Scripts" / "python.exe").exists()):
                        self._venvs.append(str(item))

        # Add current Python's venv if any
        if hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix):
            venv_path = sys.prefix
            if venv_path not in self._venvs:
                self._venvs.append(venv_path)

        # Populate selector
        self.venv_selector.clear()
        if self._venvs:
            for venv in self._venvs:
                self.venv_selector.addItem(Path(venv).name)
        else:
            self.status_label.setText(self.language_manager.get("env.no_envs", "No virtual environments found. Create one to get started."))

    def _create_venv(self):
        """Create a new virtual environment."""
        dir_path = QFileDialog.getExistingDirectory(self, self.language_manager.get("env.select_parent_dir", "Select Parent Directory"))
        if not dir_path:
            return

        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, self.language_manager.get("env.new_venv_name", "Enter name for virtual environment:"), self.language_manager.get("env.new_venv_name", "Enter name for virtual environment:"))
        if not ok or not name:
            return

        venv_path = Path(dir_path) / name

        if venv_path.exists():
            QMessageBox.warning(self, self.language_manager.get("env.error", "Error"), f"Directory already exists: {venv_path}")
            return

        try:
            self.console_output.append(f"Creating virtual environment at {venv_path}...\n")
            self.console_output.append("This may take a moment...\n")

            subprocess.run(
                [sys.executable, "-m", "venv", str(venv_path)],
                check=True,
                capture_output=True,
                text=True
            )

            self._venvs.append(str(venv_path))
            self.venv_selector.addItem(name)
            self.venv_selector.setCurrentText(name)
            self._select_venv(str(venv_path))

            QMessageBox.information(self, self.language_manager.get("env.success", "Success"), self.language_manager.get("env.venv_created", "Virtual environment created at:\n{path}").format(path=venv_path))
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, self.language_manager.get("env.error", "Error"), f"Failed to create venv:\n{e.stderr}")
        except Exception as e:
            QMessageBox.critical(self, self.language_manager.get("env.error", "Error"), f"Failed to create venv:\n{e}")

    def _delete_venv(self):
        """Delete the selected virtual environment."""
        current = self.venv_selector.currentText()
        if not current or current in [self.language_manager.get("env.virtual_env", "Virtual Environment:"), ""]:
            QMessageBox.warning(self, self.language_manager.get("env.warning", "Warning"), self.language_manager.get("env.no_env_selected", "No virtual environment selected."))
            return

        reply = QMessageBox.question(
            self, self.language_manager.get("env.confirm_delete", "Confirm Delete"),
            self.language_manager.get("env.confirm_delete_msg", "Are you sure you want to delete:\n{env_name}?\n\nThis cannot be undone!").format(env_name=current),
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        # Find the actual path
        venv_path = None
        for v in self._venvs:
            if Path(v).name == current:
                venv_path = v
                break

        if not venv_path:
            QMessageBox.warning(self, self.language_manager.get("env.error", "Error"), self.language_manager.get("env.env_not_found", "Could not find virtual environment path."))
            return

        try:
            import shutil
            shutil.rmtree(venv_path)
            self._venvs.remove(venv_path)
            idx = self.venv_selector.findText(current)
            if idx >= 0:
                self.venv_selector.removeItem(idx)
            self._current_venv = None
            self._update_status()
            QMessageBox.information(self, self.language_manager.get("env.success", "Success"), self.language_manager.get("env.venv_deleted", "Virtual environment deleted: {path}").format(path=venv_path))
        except Exception as e:
            QMessageBox.critical(self, self.language_manager.get("env.error", "Error"), f"Failed to delete venv:\n{e}")

    def _select_venv(self, venv_path):
        """Select and configure a virtual environment."""
        self._current_venv = venv_path

        # Find and select in combo
        for i in range(self.venv_selector.count()):
            if Path(self.venv_selector.itemText(i)).resolve() == Path(venv_path).resolve():
                self.venv_selector.setCurrentIndex(i)
                break

        self._update_status()
        self._load_packages()

    def _update_status(self):
        """Update the status label."""
        if self._current_venv:
            self.status_label.setText(f"Active: {self._current_venv}")
            self.status_label.setStyleSheet("color: #00aa00; font-weight: bold;")
        else:
            self.status_label.setText(self.language_manager.get("env.no_env_selected", "No environment selected"))
            self.status_label.setStyleSheet("color: #666; font-style: italic;")

    def _get_venv_python(self):
        """Get the Python executable path for the selected venv."""
        if not self._current_venv:
            return sys.executable
        
        python_path = Path(self._current_venv) / "Scripts" / "python.exe"
        if python_path.exists():
            return str(python_path)
        
        python_path = Path(self._current_venv) / "bin" / "python"
        if python_path.exists():
            return str(python_path)
        
        return sys.executable

    def _get_venv_pip(self):
        """Get the pip executable path for the selected venv."""
        if not self._current_venv:
            return "pip"
        
        pip_path = Path(self._current_venv) / "Scripts" / "pip.exe"
        if pip_path.exists():
            return str(pip_path)
        
        pip_path = Path(self._current_venv) / "bin" / "pip"
        if pip_path.exists():
            return str(pip_path)
        
        return "pip"

    def _run_command(self, command):
        """Run a command in a background thread."""
        if hasattr(self, '_worker') and self._worker and self._worker.isRunning():
            self.console_output.append("Previous command still running...\n")
            return

        self._worker = EnvWorker(command, cwd=self._current_venv or str(Path.cwd()))
        self._worker.output.connect(self.console_output.append)
        self._worker.finished.connect(lambda code: self.console_output.append(f"\n[Command finished with code: {code}]\n"))
        self._worker.start()

    def _install_package(self):
        """Install a package in the selected venv."""
        package = self.package_input.text().strip()
        if not package:
            QMessageBox.warning(self, self.language_manager.get("env.warning", "Warning"), self.language_manager.get("env.package_name", "Package name (e.g., requests)"))
            return

        pip = self._get_venv_pip()
        command = f'"{pip}" install "{package}"'
        self.console_output.append(f"\n> {command}\n")
        self._run_command(command)

    def _uninstall_package(self):
        """Uninstall a package from the selected venv."""
        package = self.package_input.text().strip()
        if not package:
            QMessageBox.warning(self, self.language_manager.get("env.warning", "Warning"), self.language_manager.get("env.package_name", "Package name (e.g., requests)"))
            return

        pip = self._get_venv_pip()
        command = f'"{pip}" uninstall "{package}" -y'
        self.console_output.append(f"\n> {command}\n")
        self._run_command(command)

    def _load_packages(self):
        """Load installed packages list."""
        self.package_list.clear()
        pip = self._get_venv_pip()
        
        try:
            result = subprocess.run(
                [pip, "list", "--format=freeze"],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                for line in result.stdout.strip().split("\n"):
                    if line.strip():
                        self.package_list.addItem(line.strip())
        except subprocess.TimeoutExpired:
            QMessageBox.warning(self, self.language_manager.get("env.warning", "Warning"), self.language_manager.get("env.package_list_timed_out", "Package list loading timed out."))
        except Exception as e:
            QMessageBox.warning(self, self.language_manager.get("env.warning", "Warning"), self.language_manager.get("env.failed_load_packages", "Failed to load packages:\n{error}").format(error=e))

    def get_active_venv(self):
        """Return the currently active virtual environment path."""
        return self._current_venv

    def get_python_version(self):
        """Return the Python version for the active venv."""
        python = self._get_venv_python()
        try:
            result = subprocess.run(
                [python, "--version"],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
        return "Unknown"

    def get_available_venvs(self):
        """Return list of available virtual environments."""
        return list(self._venvs)
