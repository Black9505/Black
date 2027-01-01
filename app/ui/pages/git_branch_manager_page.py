"""Git branch manager page widget for managing Git branches."""

import os
import subprocess
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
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


class GitWorker(QThread):
    """Runs Git commands in a background thread."""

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
                encoding="utf-8"
            )
            for line in proc.stdout:
                self.output.emit(line)
            proc.wait()
            self.finished.emit(proc.returncode)
        except Exception as e:
            self.output.emit(f"Error: {e}\n")
            self.finished.emit(-1)


class GitBranchManager(QWidget):
    """Manage Git branches from the UI."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_branch = None
        self._repo_path = None
        self._branches = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Title
        title = QLabel("Git Branch Manager")
        title.setObjectName("gitTitle")
        title.setStyleSheet("font-size: 14pt; font-weight: 700;")
        layout.addWidget(title)

        # Controls
        controls_layout = QHBoxLayout()
        
        self.repo_path_input = QLineEdit()
        self.repo_path_input.setPlaceholderText("Git repository path (default: current directory)")
        self.repo_path_input.setObjectName("repoPathInput")
        
        browse_btn = QPushButton("Browse")
        browse_btn.setObjectName("browseBtn")
        browse_btn.clicked.connect(self._browse_repo)
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("refreshBtn")
        refresh_btn.clicked.connect(self._refresh_branches)
        
        controls_layout.addWidget(QLabel("Repository:"))
        controls_layout.addWidget(self.repo_path_input, 1)
        controls_layout.addWidget(browse_btn)
        controls_layout.addWidget(refresh_btn)
        layout.addLayout(controls_layout)

        # Branch selector
        branch_layout = QHBoxLayout()
        branch_layout.addWidget(QLabel("Current Branch:"))
        
        self.branch_selector = QComboBox()
        self.branch_selector.setObjectName("branchSelector")
        branch_layout.addWidget(self.branch_selector, 1)
        
        self.status_label = QLabel("No repository selected")
        self.status_label.setObjectName("gitStatus")
        self.status_label.setStyleSheet("color: #666; font-style: italic;")
        branch_layout.addWidget(self.status_label)
        layout.addLayout(branch_layout)

        # Action buttons
        actions_layout = QHBoxLayout()
        
        self.new_branch_input = QLineEdit()
        self.new_branch_input.setPlaceholderText("New branch name")
        
        create_btn = QPushButton("Create Branch")
        create_btn.setObjectName("createBranchBtn")
        create_btn.clicked.connect(self._create_branch)
        
        checkout_btn = QPushButton("Checkout")
        checkout_btn.setObjectName("checkoutBtn")
        checkout_btn.clicked.connect(self._checkout_branch)
        
        merge_btn = QPushButton("Merge into Current")
        merge_btn.setObjectName("mergeBtn")
        merge_btn.clicked.connect(self._merge_branch)
        
        delete_btn = QPushButton("Delete Branch")
        delete_btn.setObjectName("deleteBtn")
        delete_btn.clicked.connect(self._delete_branch)
        
        pull_btn = QPushButton("Pull")
        pull_btn.setObjectName("pullBtn")
        pull_btn.clicked.connect(self._pull)
        
        push_btn = QPushButton("Push")
        push_btn.setObjectName("pushBtn")
        push_btn.clicked.connect(self._push)
        
        actions_layout.addWidget(self.new_branch_input)
        actions_layout.addWidget(create_btn)
        actions_layout.addWidget(checkout_btn)
        actions_layout.addWidget(merge_btn)
        actions_layout.addWidget(delete_btn)
        actions_layout.addWidget(pull_btn)
        actions_layout.addWidget(push_btn)
        layout.addLayout(actions_layout)

        # Splitter for branch list and log
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Branch list
        branch_widget = QWidget()
        branch_layout = QVBoxLayout(branch_widget)
        branch_layout.setContentsMargins(0, 0, 0, 0)
        
        branch_title = QLabel("Branches")
        branch_title.setStyleSheet("font-weight: 600;")
        branch_layout.addWidget(branch_title)
        
        self.branch_list = QListWidget()
        self.branch_list.setObjectName("branchList")
        self.branch_list.itemDoubleClicked.connect(self._on_branch_double_clicked)
        branch_layout.addWidget(self.branch_list)
        
        splitter.addWidget(branch_widget)

        # Git log/output
        log_widget = QWidget()
        log_layout = QVBoxLayout(log_widget)
        log_layout.setContentsMargins(0, 0, 0, 0)
        
        log_title = QLabel("Git Log / Output")
        log_title.setStyleSheet("font-weight: 600;")
        log_layout.addWidget(log_title)
        
        self.git_output = QTextEdit()
        self.git_output.setReadOnly(True)
        mono = QFont("Consolas", 9)
        if not mono.exactMatch():
            mono.setFamily("Consolas")
        self.git_output.setFont(mono)
        log_layout.addWidget(self.git_output)
        
        clear_btn = QPushButton("Clear Output")
        clear_btn.clicked.connect(self.git_output.clear)
        log_layout.addWidget(clear_btn)
        
        splitter.addWidget(log_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        
        layout.addWidget(splitter)

        # Auto-load current repo
        self._repo_path = os.getcwd()
        self.repo_path_input.setText(self._repo_path)
        self._refresh_branches()

    def _browse_repo(self):
        """Open file dialog to select repository directory."""
        dir_path = QFileDialog.getExistingDirectory(self, "Select Repository Directory")
        if dir_path:
            self.repo_path_input.setText(dir_path)
            self._repo_path = dir_path
            self._refresh_branches()

    def _refresh_branches(self):
        """Refresh the branch list."""
        self.branch_list.clear()
        self._branches = []
        
        if not self._repo_path:
            return

        try:
            result = subprocess.run(
                ["git", "branch", "-a", "--format=%(refname:short)"],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self._repo_path
            )
            
            if result.returncode == 0:
                lines = result.stdout.strip().split("\n")
                for line in lines:
                    line = line.strip()
                    if line:
                        item = QListWidgetItem(line)
                        item.setData(256, line)  # Store branch name
                        if line.startswith("*"):
                            item.setForeground(Qt.GlobalColor.darkGreen)
                            self._current_branch = line.lstrip("* ").strip()
                        self._branches.append(line)
                        self.branch_list.addItem(item)
                
                if self._current_branch:
                    self.status_label.setText(f"Current: {self._current_branch}")
                    self.status_label.setStyleSheet("color: #00aa00; font-weight: bold;")
                
                self._load_recent_log()
        except subprocess.TimeoutExpired:
            QMessageBox.warning(self, "Warning", "Git command timed out.")
        except Exception as e:
            QMessageBox.warning(self, "Warning", f"Failed to list branches:\n{e}")

    def _load_recent_log(self):
        """Load recent git log."""
        try:
            result = subprocess.run(
                ["git", "log", "--oneline", "-20"],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=self._repo_path
            )
            
            if result.returncode == 0:
                self.git_output.clear()
                self.git_output.append(result.stdout)
        except Exception:
            pass

    def _get_selected_branch(self):
        """Get the currently selected branch name."""
        current = self.branch_list.currentItem()
        if current:
            return current.data(256) or current.text()
        return None

    def _create_branch(self):
        """Create a new branch."""
        branch_name = self.new_branch_input.text().strip()
        if not branch_name:
            QMessageBox.warning(self, "Warning", "Please enter a branch name.")
            return

        reply = QMessageBox.question(
            self, "Confirm Create",
            f"Create branch: {branch_name}?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = f'git branch "{branch_name}"'
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Create Branch"))
            worker.start()
            self.new_branch_input.clear()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to create branch:\n{e}")

    def _checkout_branch(self):
        """Checkout the selected branch."""
        branch = self._get_selected_branch()
        if not branch:
            QMessageBox.warning(self, "Warning", "Please select a branch to checkout.")
            return

        branch = branch.lstrip("* ").strip()
        
        reply = QMessageBox.question(
            self, "Confirm Checkout",
            f"Checkout branch: {branch}?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = f'git checkout "{branch}"'
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Checkout"))
            worker.start()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to checkout:\n{e}")

    def _merge_branch(self):
        """Merge selected branch into current branch."""
        branch = self._get_selected_branch()
        if not branch:
            QMessageBox.warning(self, "Warning", "Please select a branch to merge.")
            return

        branch = branch.lstrip("* ").strip()
        
        reply = QMessageBox.question(
            self, "Confirm Merge",
            f"Merge {branch} into current branch?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = f'git merge "{branch}"'
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Merge"))
            worker.start()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to merge:\n{e}")

    def _delete_branch(self):
        """Delete the selected branch."""
        branch = self._get_selected_branch()
        if not branch:
            QMessageBox.warning(self, "Warning", "Please select a branch to delete.")
            return

        branch = branch.lstrip("* ").strip()
        
        if branch == self._current_branch:
            QMessageBox.warning(self, "Warning", "Cannot delete the currently checked out branch.")
            return

        reply = QMessageBox.warning(
            self, "Confirm Delete",
            f"Delete branch: {branch}?\n\nThis cannot be undone!",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = f'git branch -d "{branch}"'
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Delete"))
            worker.start()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to delete:\n{e}")

    def _pull(self):
        """Pull latest changes."""
        reply = QMessageBox.question(
            self, "Confirm Pull",
            "Pull latest changes from remote?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = "git pull"
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Pull"))
            worker.start()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to pull:\n{e}")

    def _push(self):
        """Push changes to remote."""
        reply = QMessageBox.question(
            self, "Confirm Push",
            "Push changes to remote?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        try:
            cmd = "git push"
            self.git_output.append(f"> {cmd}\n")
            worker = GitWorker(cmd, cwd=self._repo_path)
            worker.output.connect(self.git_output.append)
            worker.finished.connect(lambda code: self._on_git_finished(code, "Push"))
            worker.start()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to push:\n{e}")

    def _on_git_finished(self, returncode, action):
        """Handle Git command completion."""
        self.git_output.append(f"[{action} completed with code: {returncode}]\n")
        self._refresh_branches()

    def _on_branch_double_clicked(self, item):
        """Handle branch double-click (checkout)."""
        self.branch_list.setCurrentItem(item)
        self._checkout_branch()

    def get_current_branch(self):
        """Return the current branch name."""
        return self._current_branch

    def get_branches(self):
        """Return list of all branches."""
        return list(self._branches)

    def get_repo_path(self):
        """Return the repository path."""
        return self._repo_path
