"""Build Center page widget."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMessageBox, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget)

from app.core._path_utils import _is_link


class BuildPage(QWidget):
    """Build Center page — creates and manages EXE builds."""

    def __init__(self, parent=None, language_manager=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.app_root = app_root
        self.build_output_path = None
        self._build_history_service = None
        self._build_ui()
        self._init_build_history()
        self._populate_projects()
        self._load_build_history()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Card
        build_center_card = self._card(
            self.language_manager.get("build.center_title"),
            self.language_manager.get("build.center_card"),
        )
        self.build_center_card_labels = build_center_card.findChildren(QLabel)
        layout.addWidget(build_center_card)

        # Project selector
        self.build_project_label = QLabel(self.language_manager.get("build.project"))
        layout.addWidget(self.build_project_label)

        self.build_project_combo = QListWidget()
        self.build_project_combo.setMinimumHeight(38)
        layout.addWidget(self.build_project_combo)

        self.build_refresh_button = QPushButton(self.language_manager.get("build.refresh"))
        self.build_refresh_button.clicked.connect(self._populate_projects)
        layout.addWidget(self.build_refresh_button)

        # Entry file
        self.build_entry_label = QLabel(self.language_manager.get("build.entry"))
        layout.addWidget(self.build_entry_label)
        self.build_entry_input = QLineEdit("main.py")
        self.build_entry_input.setMinimumHeight(38)
        layout.addWidget(self.build_entry_input)

        # App name
        self.build_app_name_label = QLabel(self.language_manager.get("build.app_name"))
        layout.addWidget(self.build_app_name_label)
        self.build_app_name_input = QLineEdit()
        self.build_app_name_input.setPlaceholderText(self.language_manager.get("build.app_name_placeholder"))
        self.build_app_name_input.setMinimumHeight(38)
        layout.addWidget(self.build_app_name_input)

        # Icon
        self.build_icon_label = QLabel(self.language_manager.get("build.icon"))
        layout.addWidget(self.build_icon_label)
        icon_row = QHBoxLayout()
        self.build_icon_input = QLineEdit()
        self.build_icon_input.setReadOnly(True)
        self.build_icon_input.setPlaceholderText(self.language_manager.get("build.icon_placeholder"))
        icon_row.addWidget(self.build_icon_input)
        self.build_icon_button = QPushButton(self.language_manager.get("build.select_icon"))
        self.build_icon_button.clicked.connect(self._select_build_icon)
        icon_row.addWidget(self.build_icon_button)
        layout.addLayout(icon_row)

        # Options
        self.build_onefile_checkbox = QCheckBox(self.language_manager.get("build.onefile"))
        self.build_onefile_checkbox.setChecked(True)
        layout.addWidget(self.build_onefile_checkbox)

        self.build_windowed_checkbox = QCheckBox(self.language_manager.get("build.windowed"))
        self.build_windowed_checkbox.setChecked(True)
        layout.addWidget(self.build_windowed_checkbox)

        # Build button
        self.exe_build_button = QPushButton(self.language_manager.get("build.button"))
        self.exe_build_button.setMinimumHeight(48)
        layout.addWidget(self.exe_build_button)

        # Open folder
        self.build_open_folder_button = QPushButton(self.language_manager.get("build.open_folder"))
        self.build_open_folder_button.setEnabled(False)
        layout.addWidget(self.build_open_folder_button)

        # Status
        self.build_status_label = QLabel(self.language_manager.get("build.ready"))
        layout.addWidget(self.build_status_label)

        # Log
        self.build_log_label = QLabel(self.language_manager.get("build.log"))
        layout.addWidget(self.build_log_label)

        self.build_full_log_button = QPushButton(self.language_manager.get("build.full_log"))
        layout.addWidget(self.build_full_log_button)

        self.build_log = QTextEdit()
        self.build_log.setReadOnly(True)
        self.build_log.setMinimumHeight(220)
        self.build_log.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.build_log)

        self._populate_projects()
        # No addStretch() — let the scroll area handle it

    def _populate_projects(self):
        projects_dir = (self.app_root or Path(__file__).resolve().parent.parent.parent) / "projects"
        self.build_project_combo.clear()

        if projects_dir.exists():
            names = sorted(p.name for p in projects_dir.iterdir() if p.is_dir() and not _is_link(p))
            for name in names:
                self.build_project_combo.addItem(name)

        if self.build_project_combo.count() == 0:
            self.build_status_label.setText(self.language_manager.get("build.no_projects"))
        else:
            self.build_status_label.setText(
                self.language_manager.get("build.projects_found").format(count=self.build_project_combo.count())
            )

    def _select_build_icon(self):
        path, _ = QFileDialog.getOpenFileName(
            self.parent,
            self.language_manager.get("build.select_icon_dialog"),
            "",
            "Icon files (*.ico)",
        )
        if path:
            self.build_icon_input.setText(path)

    def _card(self, title, description):
        frame = QFrame()
        frame.setObjectName("Card")
        frame.setFixedHeight(80)
        box = QVBoxLayout(frame)
        box.setContentsMargins(18, 16, 18, 16)
        name = QLabel(title)
        name.setStyleSheet("font-size: 13pt; font-weight: 700;")
        detail = QLabel(description)
        detail.setObjectName("Muted")
        detail.setWordWrap(True)
        box.addWidget(name)
        box.addWidget(detail)
        return frame

    def get_project_name(self):
        selected = self.build_project_combo.currentItem()
        return selected.text() if selected else ""

    def get_entry_file(self):
        return self.build_entry_input.text().strip()

    def get_app_name(self):
        return self.build_app_name_input.text().strip()

    def get_icon_path(self):
        return self.build_icon_input.text().strip()

    def get_onefile(self):
        return self.build_onefile_checkbox.isChecked()

    def get_windowed(self):
        return self.build_windowed_checkbox.isChecked()

    def _init_build_history(self):
        """Initialize build history service."""
        from app.core.build_history import BuildHistoryService
        data_dir = Path(__file__).resolve().parents[3] / "data"
        self._build_history_service = BuildHistoryService(data_dir=data_dir)

    def _load_build_history(self):
        """Load build history into UI."""
        if not self._build_history_service:
            return
        # Add build history section if not exists
        if not hasattr(self, 'build_history_list'):
            history_group = QVBoxLayout()
            history_label = QLabel("ИСТОРИЯ СБОРОК")
            history_label.setObjectName("Muted")
            history_group.addWidget(history_label)

            self.build_history_list = QListWidget()
            self.build_history_list.setMinimumHeight(100)
            self.build_history_list.itemClicked.connect(self._on_history_item_clicked)
            history_group.addWidget(self.build_history_list)

            history_buttons = QHBoxLayout()
            self.rollback_build_button = QPushButton("ОТКАТИТЬСЯ")
            self.rollback_build_button.setObjectName("Action")
            history_buttons.addWidget(self.rollback_build_button)

            self.refresh_history_button = QPushButton("ОБНОВИТЬ")
            self.refresh_history_button.setObjectName("Action")
            history_buttons.addWidget(self.refresh_history_button)

            history_group.addLayout(history_buttons)
            self.build_log.parent().layout().addLayout(history_group)

            self.rollback_build_button.clicked.connect(self._rollback_build)
            self.refresh_history_button.clicked.connect(self._load_build_history)

        self.build_history_list.clear()
        records = self._build_history_service.list_records()
        # Store record SHA256 hashes as user data for reliable lookup
        for record in records:
            status = "✅" if record.success else "❌"
            item = self.build_history_list.addItem(
                f"[{status}] {record.name} ({record.size_mb:.2f} MB)"
            )
            # Store SHA256 hash for reliable rollback lookup
            item.setData(Qt.UserRole, record.sha256)

    def record_build(self, project_name, app_name, output_dir, success, error="", entry_file="main.py",
                     onefile=True, windowed=True):
        """Record a build in history."""
        from app.core.build_history import BuildRecord
        from datetime import datetime
        import os

        size = 0
        if output_dir and os.path.isdir(output_dir):
            for dirpath, dirnames, filenames in os.walk(output_dir):
                for f in filenames:
                    size += os.path.getsize(os.path.join(dirpath, f))

        record = BuildRecord(
            project_name=project_name,
            app_name=app_name,
            timestamp=datetime.now(),
            build_id=f"{project_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            entry_file=entry_file,
            onefile=onefile,
            windowed=windowed,
            output_dir=Path(output_dir) if output_dir else None,
            success=success,
            error=error,
            size_bytes=size,
        )
        self._build_history_service.add_record(record)
        self._load_build_history()

    def _on_history_item_clicked(self, item):
        """Handle item click — no-op, just for future expansion."""
        pass

    def _rollback_build(self):
        """Rollback to selected build using SHA256 hash for reliable lookup."""
        current_item = self.build_history_list.currentItem()
        if current_item is None:
            QMessageBox.warning(self,
                self.language_manager.get("build.rollback_title", "Откат сборки"),
                self.language_manager.get("build.rollback_select", "Выберите сборку для отката"))
            return

        # Get stored SHA256 hash
        record_sha256 = current_item.data(Qt.UserRole)
        if not record_sha256:
            QMessageBox.warning(self,
                self.language_manager.get("build.rollback_error", "Ошибка"),
                self.language_manager.get("build.rollback_error", "Не удалось определить сборку"))
            return

        # Find record by SHA256 hash
        records = self._build_history_service.list_records()
        record = None
        for r in records:
            if r.sha256 == record_sha256:
                record = r
                break

        if record is None:
            QMessageBox.critical(self,
                self.language_manager.get("build.rollback_error", "Ошибка"),
                self.language_manager.get("build.rollback_error", "Сборка не найдена в истории"))
            return

        if not record.output_dir or not record.output_dir.exists():
            QMessageBox.critical(self,
                self.language_manager.get("build.rollback_error", "Ошибка"),
                self.language_manager.get("build.rollback_error", "Файлы сборки не найдены: {path}").format(path=record.output_dir))
            return

        reply = QMessageBox.question(
            self,
            self.language_manager.get("build.rollback_confirm", "Подтверждение отката"),
            self.language_manager.get("build.rollback_confirm", "Откатить к '{name}'?\nТекущие файлы будут перезаписаны.").format(name=record.name),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        # Find target dist directory
        dist_dir = Path(__file__).resolve().parents[3] / "dist" / record.project_name
        if self._build_history_service.rollback_to(record, dist_dir):
            QMessageBox.information(self,
                self.language_manager.get("build.rollback_success", "Откат выполнен"),
                self.language_manager.get("build.rollback_success_body", "Сборка '{name}' восстановлена").format(name=record.name))
        else:
            QMessageBox.critical(self,
                self.language_manager.get("build.rollback_failed", "Ошибка"),
                self.language_manager.get("build.rollback_failed", "Не удалось выполнить откат"))
