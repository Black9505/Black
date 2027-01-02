"""Settings page widget with project preview panel."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

from app.core.app_settings import get_style, get_theme, get_ui_language, set_style, set_theme, set_ui_language
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)
from PySide6.QtWidgets import QCheckBox as QCheckBoxWidget


class SettingsPage(QWidget):
    """Settings page — language selection and project preview."""

    LANGUAGE_SETTING = "ui/language"

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        language_manager=None,
        workspace_root: Optional[str] = None,
        apply_stylesheet=None,
    ) -> None:
        super().__init__(parent)
        self.language_manager = language_manager
        self._workspace_root = Path(workspace_root).resolve() if workspace_root else None
        self._apply_stylesheet = apply_stylesheet
        self._build_ui()
        self._connect_signals()
        self._load_saved_language()
        self._load_saved_theme()
        self._load_saved_style()
        self._load_update_state()
        self._load_model_profiles()

    def _load_model_profiles(self):
        """Load and display model profiles."""
        try:
            from app.core.model_manager import ModelManager

            data_dir = Path(__file__).resolve().parents[3] / "data"
            self.model_manager = ModelManager(data_dir)

            profiles = self.model_manager.list_profiles(enabled_only=True)
            self.models_list.clear()

            for profile in profiles:
                self.models_list.addItem(
                    f"[{profile['provider'].upper()}] {profile['name']}: {profile['model_name']} "
                    f"(temp={profile['temperature']}, ctx={profile['num_ctx']})"
                )

            self.models_info_label.setText(
                self.language_manager.get("settings.active_models", "Active models: {count}").format(
                    count=len(profiles)
                )
            )
            self.models_status.setText(self.language_manager.get("settings.models_loaded", "Model profiles loaded"))

        except Exception as error:
            self.models_status.setText(self.language_manager.get("settings.error_loading_models").format(error=error))
            self.model_manager = None

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # --- Language section ---
        self.settings_language_label = QLabel()
        self.settings_language_label.setObjectName("PageTitle")
        layout.addWidget(self.settings_language_label)

        self.language_combo = QComboBox()
        self.language_combo.setMinimumWidth(240)
        self.language_combo.addItem("Русский", "ru")
        self.language_combo.addItem("English", "en")
        layout.addWidget(self.language_combo)

        # --- Theme section ---
        theme_group = QGroupBox("Тема оформления")
        theme_layout = QVBoxLayout(theme_group)

        self.theme_label = QLabel()
        self.theme_label.setObjectName("Muted")
        theme_layout.addWidget(self.theme_label)

        self.theme_combo = QComboBox()
        self.theme_combo.setMinimumWidth(240)
        self.theme_combo.addItem("\u2600\ufe0f  Тёмная", "dark")
        self.theme_combo.addItem("\u263c\ufe0f  Светлая", "light")
        theme_layout.addWidget(self.theme_combo)

        self.theme_status = QLabel("")
        self.theme_status.setObjectName("Muted")
        theme_layout.addWidget(self.theme_status)

        layout.addWidget(theme_group)

        # --- Style section ---
        style_group = QGroupBox("Стиль оформления")
        style_layout = QVBoxLayout(style_group)

        self.style_label = QLabel()
        self.style_label.setObjectName("Muted")
        self.style_label.setText("Выберите визуальный стиль интерфейса:")
        style_layout.addWidget(self.style_label)

        self.style_combo = QComboBox()
        self.style_combo.setMinimumWidth(240)
        self.style_combo.addItem("🎨 Классический (по умолчанию)", "default")
        self.style_combo.addItem("🔮 Glassmorphism (стекло + градиенты)", "glassmorphism")
        self.style_combo.addItem("🟩 Monokai (ретро-код)", "monokai")
        self.style_combo.addItem("⚡ Neon Cyber (неон)", "neon_cyber")
        style_layout.addWidget(self.style_combo)

        self.style_status = QLabel("")
        self.style_status.setObjectName("Muted")
        style_layout.addWidget(self.style_status)

        layout.addWidget(style_group)

        # --- AI Models section ---
        models_group = QGroupBox(self.language_manager.get("settings.ai_models", "AI Models"))
        models_layout = QVBoxLayout(models_group)

        self.models_info_label = QLabel()
        self.models_info_label.setObjectName("Muted")
        models_layout.addWidget(self.models_info_label)

        self.models_list = QListWidget()
        self.models_list.setMinimumHeight(150)
        models_layout.addWidget(self.models_list)

        models_buttons = QVBoxLayout()
        self.add_model_button = QPushButton(self.language_manager.get("settings.add_model", "ADD MODEL"))
        self.add_model_button.setObjectName("Action")
        self.add_model_button.clicked.connect(self.add_model_dialog)
        models_buttons.addWidget(self.add_model_button)

        self.remove_model_button = QPushButton(self.language_manager.get("settings.remove_model", "REMOVE MODEL"))
        self.remove_model_button.setObjectName("Action")
        self.remove_model_button.clicked.connect(self.remove_selected_model)
        models_buttons.addWidget(self.remove_model_button)

        self.compare_models_button = QPushButton(self.language_manager.get("settings.compare_models", "COMPARE MODELS"))
        self.compare_models_button.setObjectName("Action")
        self.compare_models_button.clicked.connect(self.compare_models_dialog)
        models_buttons.addWidget(self.compare_models_button)

        models_layout.addLayout(models_buttons)

        self.models_status = QLabel("")
        self.models_status.setObjectName("Muted")
        models_layout.addWidget(self.models_status)

        layout.addWidget(models_group)

        self.settings_status = QLabel("")
        self.settings_status.setObjectName("Muted")
        layout.addWidget(self.settings_status)

        # --- Project Preview section ---
        preview_group = QGroupBox("Предварительный просмотр проекта")
        preview_layout = QVBoxLayout(preview_group)

        # Project info label
        self.preview_project_name = QLabel(self.language_manager.get("settings.project_not_selected"))
        self.preview_project_name.setObjectName("SubTitle")
        preview_layout.addWidget(self.preview_project_name)

        # File count label
        self.preview_file_count = QLabel(self.language_manager.get("settings.file_count").format(count=0))
        self.preview_file_count.setObjectName("Muted")
        preview_layout.addWidget(self.preview_file_count)

        # Size label
        self.preview_total_size = QLabel(self.language_manager.get("settings.total_size").format(size="0 Б"))
        self.preview_total_size.setObjectName("Muted")
        preview_layout.addWidget(self.preview_total_size)

        # File list with search
        search_layout = QVBoxLayout()

        self.preview_search = QLabel(self.language_manager.get("settings.search_label"))
        self.preview_search.setObjectName("Muted")
        search_layout.addWidget(self.preview_search)

        self.preview_search_input = QLineEdit()
        self.preview_search_input.setPlaceholderText("Введите текст для поиска...")
        self.preview_search_input.textChanged.connect(self._filter_file_list)
        search_layout.addWidget(self.preview_search_input)

        self.preview_file_list = QListWidget()
        self.preview_file_list.setMinimumHeight(150)
        search_layout.addWidget(self.preview_file_list)

        preview_layout.addLayout(search_layout)
        layout.addWidget(preview_group)

        # Scan button
        self.scan_button = QPushButton("Сканировать проект")
        self.scan_button.clicked.connect(self._scan_project)
        layout.addWidget(self.scan_button)

        # --- Project Backup section ---
        backup_group = QGroupBox(self.language_manager.get("settings.backup_group", "Резервное копирование проектов"))
        backup_layout = QVBoxLayout(backup_group)

        # Backup list
        self.backup_list = QListWidget()
        self.backup_list.setMinimumHeight(120)
        backup_layout.addWidget(self.backup_list)

        # Backup actions
        backup_buttons = QHBoxLayout()
        self.backup_create_button = QPushButton(self.language_manager.get("settings.backup_create", "СОЗДАТЬ БЭКАП"))
        self.backup_create_button.setObjectName("Action")
        self.backup_restore_button = QPushButton(self.language_manager.get("settings.backup_restore", "ВОССТАНОВИТЬ"))
        self.backup_restore_button.setObjectName("Action")
        self.backup_delete_button = QPushButton(self.language_manager.get("settings.backup_delete", "УДАЛИТЬ"))
        self.backup_delete_button.setObjectName("Action")
        self.backup_auto_button = QPushButton(self.language_manager.get("settings.backup_auto", "АВТО-БЭКАП ПЕРЕД РЕМОНТОМ"))
        self.backup_auto_button.setObjectName("Action")
        backup_buttons.addWidget(self.backup_create_button)
        backup_buttons.addWidget(self.backup_restore_button)
        backup_buttons.addWidget(self.backup_delete_button)
        backup_buttons.addWidget(self.backup_auto_button)
        backup_layout.addLayout(backup_buttons)

        # Backup status
        self.backup_status = QLabel("")
        self.backup_status.setObjectName("Muted")
        backup_layout.addWidget(self.backup_status)

        layout.addWidget(backup_group)

        # --- Updates section ---
        updates_group = QGroupBox("Обновления")
        updates_layout = QVBoxLayout(updates_group)

        self.updates_current_version = QLabel()
        self.updates_current_version.setObjectName("Muted")
        updates_layout.addWidget(self.updates_current_version)

        self.updates_status = QLabel("")
        self.updates_status.setObjectName("Muted")
        updates_layout.addWidget(self.updates_status)

        updates_buttons = QHBoxLayout()
        self.check_updates_button = QPushButton("🔄 Проверить обновления")
        self.check_updates_button.setObjectName("Action")
        self.check_updates_button.clicked.connect(self._check_for_updates)
        updates_buttons.addWidget(self.check_updates_button)

        self.download_update_button = QPushButton("⬇️ Скачать обновление")
        self.download_update_button.setObjectName("Action")
        self.download_update_button.clicked.connect(self._download_update)
        self.download_update_button.setEnabled(False)
        updates_buttons.addWidget(self.download_update_button)

        updates_layout.addLayout(updates_buttons)

        # Auto-update toggle
        self.auto_update_checkbox = QCheckBoxWidget("🔄 Автопроверка обновлений при запуске")
        self.auto_update_checkbox.setObjectName("Action")
        self.auto_update_checkbox.stateChanged.connect(self._on_auto_update_changed)
        updates_layout.addWidget(self.auto_update_checkbox)

        # Download progress
        self.update_progress_label = QLabel("")
        self.update_progress_label.setObjectName("Muted")
        self.update_progress_label.setVisible(False)
        updates_layout.addWidget(self.update_progress_label)

        layout.addWidget(updates_group)

    def _check_for_updates(self) -> None:
        """Check for updates from GitHub."""
        from app.core.updater import check_for_updates, UpdateInfo

        self.check_updates_button.setEnabled(False)
        self.check_updates_button.setText("⏳ Проверка...")
        self.updates_status.setText("Проверка обновлений на GitHub...")

        try:
            update = check_for_updates()
            if update and update.is_available:
                self._show_update_available(update)
            elif update:
                self.updates_status.setText(f"Установлена последняя версия {update.version}")
            else:
                self.updates_status.setText("Не удалось проверить обновления")
        except Exception as error:
            self.updates_status.setText(f"Ошибка: {error}")
        finally:
            self.check_updates_button.setEnabled(True)
            self.check_updates_button.setText("🔄 Проверить обновления")

    def _show_update_available(self, update: UpdateInfo) -> None:
        """Show dialog with update information."""
        from PySide6.QtWidgets import QDialog, QTextEdit

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Доступно обновление {update.version}")
        dialog.resize(500, 400)
        layout = QVBoxLayout(dialog)

        title = QLabel(f"🎉 Доступна новая версия: {update.version}")
        title.setStyleSheet("font-size: 14pt; font-weight: 700; color: #4a8c00;")
        layout.addWidget(title)

        body = QTextEdit()
        body.setReadOnly(True)
        body.setMarkdown(update.body)
        body.setMaximumHeight(200)
        layout.addWidget(body)

        buttons = QHBoxLayout()
        install_btn = QPushButton("⬇️ Скачать и установить")
        install_btn.setObjectName("Action")
        install_btn.clicked.connect(lambda: self._start_download(update, dialog))
        buttons.addWidget(install_btn)

        dismiss_btn = QPushButton("Позже")
        dismiss_btn.clicked.connect(dialog.accept)
        buttons.addWidget(dismiss_btn)
        layout.addLayout(buttons)

        dialog.exec()

    def _start_download(self, update: UpdateInfo, dialog) -> None:
        """Start downloading update."""
        dialog.accept()
        self.download_update_button.setEnabled(False)
        self.update_progress_label.setVisible(True)
        self.update_progress_label.setText("Загрузка...")

        try:
            from app.core.updater import download_update

            def on_progress(downloaded: int, total: int) -> None:
                percent = int(downloaded * 100 / total)
                size_mb = downloaded / 1024 / 1024
                total_mb = total / 1024 / 1024
                self.update_progress_label.setText(
                    f"Загрузка: {percent}% ({size_mb:.1f}/{total_mb:.1f} МБ)"
                )

            download_path = download_update(update, progress_callback=on_progress)
            if download_path:
                self.update_progress_label.setText(f"✅ Загружено: {download_path.name}")
                self._install_update(download_path)
            else:
                self.update_progress_label.setText("❌ Ошибка загрузки")
        except Exception as error:
            self.update_progress_label.setText(f"❌ Ошибка: {error}")

    def _download_update(self) -> None:
        """Trigger download of latest update."""
        from app.core.updater import check_for_updates

        update = check_for_updates()
        if update and update.is_available:
            self._start_download(update, None)
        else:
            self.updates_status.setText("Нет доступных обновлений")

    def _install_update(self, exe_path: Path) -> None:
        """Install the downloaded update."""
        from app.core.updater import install_update

        if install_update(exe_path):
            self.update_progress_label.setText(
                "✅ Обновление установлено! Приложение перезапустится..."
            )
            # Close after short delay
            QTimer.singleShot(3000, self.close)
        else:
            self.update_progress_label.setText(
                f"⚠️ Скопируйте вручную:\n{exe_path}"
            )

    def _on_auto_update_changed(self, state: int) -> None:
        """Handle auto-update toggle change."""
        from app.core.updater import set_auto_check

        set_auto_check(state == Qt.CheckState.Checked.value)

    def _load_update_state(self) -> None:
        """Load current update state."""
        from app.core.app_settings import get_setting
        from app.core.updater import CURRENT_VERSION

        self.updates_current_version.setText(f"Текущая версия: v{CURRENT_VERSION}")

        # Load auto-update setting
        auto_check = get_setting("app.auto_check_updates", True)
        self.auto_update_checkbox.setChecked(auto_check)

    def _filter_file_list(self, text: str) -> None:
        """Filter the file list based on search text."""
        for i in range(self.preview_file_list.count()):
            item = self.preview_file_list.item(i)
            if text.lower() in item.text().lower():
                item.setHidden(False)
            else:
                item.setHidden(True)

    def _connect_signals(self) -> None:
        """Connect language combo to save on change."""
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.style_combo.currentIndexChanged.connect(self._on_style_changed)
        # Backup signals
        self.backup_create_button.clicked.connect(self._backup_create)
        self.backup_restore_button.clicked.connect(self._backup_restore)
        self.backup_delete_button.clicked.connect(self._backup_delete)
        self.backup_auto_button.clicked.connect(self._backup_auto_before_repair)

    def _load_saved_language(self) -> None:
        """Load saved language from unified settings."""
        saved = get_ui_language()
        self.set_current_language(saved)

    def _load_saved_theme(self) -> None:
        """Load saved theme from unified settings and apply it."""
        theme = get_theme()
        self.set_current_theme(theme)

    def _load_saved_style(self) -> None:
        """Load saved style from unified settings and apply it."""
        style = get_style()
        self.set_current_style(style)

    def _on_style_changed(self, index: int) -> None:
        """Save and apply style when changed."""
        style = self.style_combo.itemData(index)
        if style and self._apply_stylesheet:
            self._apply_stylesheet(get_theme())
            set_style(style)
            self.style_status.setText(f"Стиль: {self.style_combo.currentText()}")

    def _on_language_changed(self, index: int) -> None:
        """Save language selection when changed."""
        language = self.language_combo.itemData(index)
        if language:
            set_ui_language(language)
            self.settings_status.setText(self.language_manager.get("settings.language_saved").format(language=language))
            if self.language_manager:
                self.language_manager.set_language(language)

    def _on_theme_changed(self, index: int) -> None:
        """Save and apply theme when changed."""
        theme = self.theme_combo.itemData(index)
        if theme and self._apply_stylesheet:
            self._apply_stylesheet(theme)
            set_theme(theme)
            self.theme_status.setText(self.language_manager.get("settings.theme_status").format(theme=theme))

    def get_current_language(self) -> Optional[str]:
        """Return the currently selected language code."""
        return self.language_combo.currentData()

    def set_current_language(self, language: str) -> None:
        """Set the current language by code."""
        index = self.language_combo.findData(language)
        if index >= 0:
            self.language_combo.setCurrentIndex(index)

    def set_current_theme(self, theme: str) -> None:
        """Set the current theme by name."""
        index = self.theme_combo.findData(theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
            if self._apply_stylesheet:
                self._apply_stylesheet(theme)

    def set_current_style(self, style: str) -> None:
        """Set the current style by name."""
        index = self.style_combo.findData(style)
        if index >= 0:
            self.style_combo.setCurrentIndex(index)
            if self._apply_stylesheet:
                self._apply_stylesheet(get_theme())

    def set_workspace_root(self, path: str) -> None:
        """Update the workspace root path and auto-scan."""
        resolved = Path(path).resolve()
        if not resolved.is_dir():
            logger.warning("Workspace path does not exist or is not a directory: %s", resolved)
            return
        self._workspace_root = resolved
        self._scan_project()

    def add_model_dialog(self) -> None:
        """Open dialog to add a new model profile."""
        if not hasattr(self, "model_manager") or self.model_manager is None:
            self.models_status.setText(self.language_manager.get("settings.model_manager_unavailable"))
            return

        from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QFormLayout, QMessageBox, QSpinBox

        dialog = QDialog(self)
        dialog.setWindowTitle("Add AI Model")
        dialog.resize(450, 500)
        layout = QFormLayout(dialog)

        # Provider selection
        provider_combo = QComboBox()
        for provider in ["ollama", "openai", "anthropic", "gemini"]:
            provider_combo.addItem(provider.capitalize(), provider)
        provider_combo.setCurrentText("ollama")
        layout.addRow("Provider:", provider_combo)

        name_input = QLineEdit()
        name_input.setPlaceholderText("My Model")
        layout.addRow("Name:", name_input)

        model_input = QLineEdit()
        model_input.setPlaceholderText("qwen2.5-coder:7b")
        layout.addRow("Model Name:", model_input)

        # API Key field (hidden for Ollama)
        api_key_input = QLineEdit()
        api_key_input.setPlaceholderText("sk-...")
        api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        api_key_layout = QVBoxLayout()
        api_key_layout.addWidget(api_key_input)
        show_key_checkbox = self._create_show_key_checkbox(api_key_input)
        api_key_layout.addWidget(show_key_checkbox)
        api_key_group = QWidget()
        api_key_group.setLayout(api_key_layout)

        url_input = QLineEdit()
        url_input.setText("http://localhost:11434")

        # Provider hint label
        provider_hints = {
            "ollama": (
                "<b>✅ Бесплатно и безлимитно</b><br>"
                "• Полностью локально — данные не уходят наружу<br>"
                "• Без API ключа — работает сразу<br>"
                "• Модели: qwen2.5-coder, llama3, mistral, codellama<br>"
                "• Требуется: установленный Ollama + скачанная модель<br>"
                "• <i>Идеально для разработки и экспериментов</i>"
            ),
            "openai": (
                "<b>❌ Платно</b> • Точные цены:<br>"
                "• GPT-4o-mini: <b>$0.25/1М input</b> + $1/1М output<br>"
                "• GPT-4o: <b>$2.50/1М input</b> + $10/1М output<br>"
                "• GPT-4 Turbo: <b>$10/1М input</b> + $30/1М output<br>"
                "• Ключ: <a href='https://platform.openai.com/api-keys'>platform.openai.com/api-keys</a><br>"
                "• 💡 Рекомендация: <b>GPT-4o-mini</b> — лучший баланс цена/качество"
            ),
            "anthropic": (
                "<b>⚠️ Платно</b> • Пробный кредит $5 для новых аккаунтов<br>"
                "• Claude 3.5 Sonnet: <b>$3/1М input</b> + $15/1М output<br>"
                "• Claude 3 Haiku: <b>$0.25/1М input</b> + $1.25/1М output<br>"
                "• Ключ: <a href='https://console.anthropic.com/settings/keys'>console.anthropic.com</a><br>"
                "• 💡 Рекомендация: <b>Claude 3.5 Sonnet</b> — лучший код-генератор"
            ),
            "gemini": (
                "<b>✅ Бесплатно</b> • Щедрый бесплатный тариф:<br>"
                "• <b>15 запросов/мин</b>, <b>1М токенов/день</b> бесплатно<br>"
                "• Gemini 1.5 Flash: <b>$0.075/1М input</b> + $0.30/1М output<br>"
                "• Gemini 1.5 Pro: <b>$0.075/1М input</b> + $0.30/1М output<br>"
                "• Ключ: <a href='https://aistudio.google.com/app/apikey'>aistudio.google.com/app/apikey</a><br>"
                "• 💡 Рекомендация: <b>Gemini 1.5 Flash</b> — быстрый и бесплатный"
            ),
        }
        self.provider_hint_label = QLabel(provider_hints["ollama"])
        self.provider_hint_label.setObjectName("Muted")
        self.provider_hint_label.setWordWrap(True)
        self.provider_hint_label.setTextFormat(Qt.RichText)
        self.provider_hint_label.setOpenExternalLinks(True)
        self.provider_hint_label.setStyleSheet(
            "color: #9CA3AF; font-size: 9pt; padding: 8px; background: #1A1A2E; border-radius: 6px; border: 1px solid #2D2D3A;"
        )

        def on_provider_changed(index: int):
            provider = provider_combo.itemData(index)
            self.provider_hint_label.setText(provider_hints.get(provider, ""))
            if provider == "ollama":
                api_key_input.setVisible(False)
                url_input.setVisible(True)
            else:
                api_key_input.setVisible(True)
                url_input.setVisible(False)

        provider_combo.currentIndexChanged.connect(on_provider_changed)

        layout.addRow("API URL:", url_input)
        layout.addRow("", self.provider_hint_label)
        layout.addRow("API Key:", api_key_group)

        temp_spin = QDoubleSpinBox()
        temp_spin.setRange(0.0, 2.0)
        temp_spin.setValue(0.7)
        layout.addRow("Temperature:", temp_spin)

        ctx_spin = QSpinBox()
        ctx_spin.setRange(1024, 65536)
        ctx_spin.setValue(8192)
        layout.addRow("Context Size:", ctx_spin)

        ok_button = QPushButton("Add")
        cancel_button = QPushButton("Cancel")
        buttons_layout = QVBoxLayout()
        buttons_layout.addWidget(ok_button)
        buttons_layout.addWidget(cancel_button)
        layout.addRow("", buttons_layout)

        def on_add():
            name = name_input.text().strip()
            model = model_input.text().strip()
            provider = provider_combo.currentData()
            api_url = url_input.text().strip()
            api_key = api_key_input.text().strip()

            if not name or not model:
                QMessageBox.warning(dialog, "Error", "Name and Model are required")
                return

            # For cloud providers, require API key
            if provider != "ollama" and not api_key:
                QMessageBox.warning(
                    dialog,
                    "Error",
                    f"API Key is required for {provider.capitalize()}",
                )
                return

            # Validate URL scheme for non-Ollama
            if provider != "ollama":
                from urllib.parse import urlparse

                parsed = urlparse(api_url)
                if parsed.scheme not in ("http", "https"):
                    QMessageBox.warning(
                        dialog,
                        "Error",
                        f"Invalid URL scheme: {parsed.scheme!r}. Only 'http' and 'https' are allowed.",
                    )
                    return

            # Store API key in keyring
            if provider != "ollama" and api_key:
                try:
                    from app.core.api_keyring import get_keyring_manager

                    keyring_mgr = get_keyring_manager()
                    keyring_mgr.set_api_key(provider, api_key)
                except Exception as exc:
                    logger.warning("Failed to store API key: %s", exc)

            from app.core.model_manager import ModelProfile

            profile = ModelProfile(
                name=name,
                model_name=model,
                provider=provider,
                api_url=api_url,
                temperature=temp_spin.value(),
                num_ctx=ctx_spin.value(),
            )

            result = self.model_manager.add_profile(profile)
            if result.get("success"):
                self._load_model_profiles()
                dialog.accept()
            else:
                QMessageBox.critical(dialog, "Error", result.get("error", "Failed to add model"))

        ok_button.clicked.connect(on_add)
        cancel_button.clicked.connect(dialog.reject)
        dialog.exec()

    def remove_selected_model(self) -> None:
        """Remove the selected model profile."""
        if not hasattr(self, "model_manager") or self.model_manager is None:
            return

        selected = self.models_list.selectedItems()
        if not selected:
            QMessageBox.information(self, "Info", "Please select a model to remove")
            return

        model_text = selected[0].text()
        model_name = model_text.split(":")[0].strip() if ":" in model_text else model_text

        confirm = QMessageBox.question(
            self,
            "Confirm Remove",
            f"Remove model '{model_name}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if confirm == QMessageBox.Yes:
            result = self.model_manager.remove_profile(model_name)
            if result.get("success"):
                self._load_model_profiles()
            else:
                QMessageBox.critical(self, "Error", result.get("error", "Failed to remove model"))

    def compare_models_dialog(self) -> None:
        """Open dialog to compare models."""
        if not hasattr(self, "model_manager") or self.model_manager is None:
            self.models_status.setText(self.language_manager.get("settings.model_manager_unavailable"))
            return

        # Get task from user
        from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox, QPushButton, QTextEdit, QVBoxLayout

        task, ok = QInputDialog.getText(
            self,
            "Compare Models",
            "Enter task to test (short prompt):",
            text="Explain Python decorators",
        )

        if not ok or not task.strip():
            return

        # Get profile names
        profiles = self.model_manager.list_profiles(enabled_only=True)
        if len(profiles) < 2:
            QMessageBox.information(
                self,
                "Not Enough Models",
                "At least 2 enabled models required for comparison",
            )
            return

        profile_names = [p["name"] for p in profiles]

        # Run comparison
        self.models_status.setText(self.language_manager.get("settings.comparing_models"))
        self.models_list.setEnabled(False)

        try:
            result = self.model_manager.compare_models(task.strip(), profile_names)

            if result.get("success"):
                # Show results in dialog
                dialog = QDialog(self)
                dialog.setWindowTitle("Model Comparison Results")
                dialog.resize(800, 600)
                layout = QVBoxLayout(dialog)

                info_label = QLabel(
                    f"Task: {result.get('task', '')}\n" f"Models compared: {result.get('profiles_compared', 0)}"
                )
                layout.addWidget(info_label)

                text_edit = QTextEdit()
                text_edit.setReadOnly(True)

                for profile_name, data in result.get("results", {}).items():
                    text_edit.append(f"\n{'='*60}")
                    text_edit.append(f"MODEL: {profile_name}")
                    text_edit.append(f"{'='*60}\n")

                    if data.get("success"):
                        text_edit.append(data.get("response", "No response"))
                    else:
                        text_edit.append(f"ERROR: {data.get('error', 'Unknown')}")

                layout.addWidget(text_edit)

                close_button = QPushButton("Close")
                close_button.clicked.connect(dialog.accept)
                layout.addWidget(close_button)

                dialog.exec()

                self.models_status.setText(self.language_manager.get("settings.comparison_complete"))
            else:
                QMessageBox.critical(
                    self,
                    "Comparison Failed",
                    result.get("error", "Unknown error"),
                )

        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
        finally:
            self.models_list.setEnabled(True)

    def _scan_project(self) -> None:
        """Scan the workspace root and populate the preview panel."""
        if not self._workspace_root or not self._workspace_root.is_dir():
            self.preview_project_name.setText("Проект: папка не найдена")
            self.preview_file_count.setText(self.language_manager.get("settings.file_count").format(count=0))
            self.preview_total_size.setText(self.language_manager.get("settings.total_size").format(size="0 Б"))
            self.preview_file_list.clear()
            return

        # List subdirectories as projects
        projects = [d for d in self._workspace_root.iterdir() if d.is_dir() and not d.name.startswith(".")]

        if not projects:
            self.preview_project_name.setText("Проект: нет проектов")
            self.preview_file_count.setText(self.language_manager.get("settings.file_count").format(count=0))
            self.preview_total_size.setText(self.language_manager.get("settings.total_size").format(size="0 Б"))
            self.preview_file_list.clear()
            return

        # Show info for ALL projects
        project_names = [p.name for p in projects]
        self.preview_project_name.setText(f"Проекты: {', '.join(project_names[:5])}" +
                                          (f" и ещё {len(projects) - 5}" if len(projects) > 5 else ""))

        # Count files and total size across ALL projects
        file_count = 0
        total_size = 0
        file_names: list[str] = []

        for project in projects:
            for root_dir, dirs, files in self._walk_project(project, max_depth=20):
                for fname in files:
                    fpath = root_dir / fname
                    if fpath.is_file() and not fpath.is_symlink():
                        try:
                            total_size += fpath.stat().st_size
                            rel_path = fpath.relative_to(project)
                            file_names.append(f"{project.name}/{rel_path}")
                        except OSError:
                            pass
                    file_count += 1

        self.preview_file_count.setText(f"Файлов: {file_count}")
        self.preview_total_size.setText(f"Размер: {self._format_size(total_size)}")

        # Populate file list (limit to 100 items)
        self.preview_file_list.clear()
        for fname in sorted(file_names)[:100]:
            self.preview_file_list.addItem(fname)

        if len(file_names) > 100:
            self.preview_file_list.addItem(f"... и ещё {len(file_names) - 100} файлов")

    @staticmethod
    def _walk_project(root: Path, max_depth: int = 20):
        """Walk project directory, skipping common ignore patterns and limiting depth."""
        ignore = {".git", ".venv", "venv", "node_modules", "__pycache__"}
        for depth, (current, dirs, files) in enumerate(os.walk(root, topdown=True, followlinks=False)):
            if depth >= max_depth:
                break
            dirs[:] = [d for d in dirs if d not in ignore]
            yield Path(current), dirs, files

    @staticmethod
    def _format_size(size: int) -> str:
        """Format bytes into human-readable string."""
        for unit in ("Б", "КБ", "МБ", "ГБ"):
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} ТБ"

    @staticmethod
    def _create_show_key_checkbox(password_field: QLineEdit) -> QCheckBoxWidget:
        """Create a checkbox to show/hide the API key."""
        from PySide6.QtWidgets import QCheckBox

        checkbox = QCheckBox("Show")
        checkbox.setFixedWidth(50)
        checkbox.stateChanged.connect(
            lambda state: password_field.setEchoMode(
                QLineEdit.EchoMode.Normal if state else QLineEdit.EchoMode.Password
            )
        )
        return checkbox

    # ------------------------------------------------------------------
    # PROJECT BACKUP
    # ------------------------------------------------------------------

    def _init_backup_service(self) -> None:
        """Initialize ProjectBackupService if not already done."""
        if not hasattr(self, "_backup_service") or self._backup_service is None:
            from app.core.project_backup import ProjectBackupService

            data_dir = Path(__file__).resolve().parents[3] / "data"
            self._backup_service = ProjectBackupService(backups_dir=data_dir / "project_backups")

    def _load_backups(self, project_name: str | None = None) -> None:
        """Load backup list into the UI."""
        self._init_backup_service()
        self.backup_list.clear()
        backups = self._backup_service.list_backups(project_name)
        for backup in backups:
            self.backup_list.addItem(
                f"[{backup.created_at.strftime('%Y-%m-%d %H:%M')}] {backup.project_name} "
                f"({backup.size_mb:.2f} MB, {backup.file_type})"
            )
        self.backup_status.setText(self.language_manager.get("settings.backup_loaded", "Загружено бэкапов: {count}").format(count=len(backups)))

    def _backup_create(self) -> None:
        """Create a backup of the selected project."""
        self._init_backup_service()
        selected = self._projects_page.projects_list.selectedItems() if hasattr(self, "_projects_page") else []
        if not selected:
            # Use workspace root projects
            workspace = self._workspace_root
            if not workspace:
                self.backup_status.setText(self.language_manager.get("settings.backup_no_project", "Сначала выберите проект в вкладке Projects"))
                return
            # List projects in workspace
            projects = [d for d in workspace.iterdir() if d.is_dir() and not d.name.startswith(".")]
            if not projects:
                self.backup_status.setText(self.language_manager.get("settings.backup_no_project", "Сначала выберите проект в вкладке Projects"))
                return
            project_name = projects[0].name
            project_path = projects[0]
        else:
            project_name = selected[0].text()
            projects_root = (Path(__file__).resolve().parents[3] / "projects")
            project_path = projects_root / project_name

        if not project_path.exists():
            self.backup_status.setText(self.language_manager.get("settings.backup_not_found", "Проект не найден: {name}").format(name=project_name))
            return

        try:
            backup = self._backup_service.create_backup(project_path, project_name, "zip")
            self.backup_status.setText(
                self.language_manager.get("settings.backup_created", "Бэкап создан: {name} ({size} MB)").format(
                    name=backup.name, size=backup.size_mb
                )
            )
            self._load_backups()
        except Exception as exc:
            self.backup_status.setText(self.language_manager.get("settings.backup_error", "Ошибка: {error}").format(error=exc))

    def _backup_restore(self) -> None:
        """Restore from selected backup."""
        self._init_backup_service()
        current_row = self.backup_list.currentRow()
        if current_row < 0:
            self.backup_status.setText(self.language_manager.get("settings.backup_select", "Выберите бэкап для восстановления"))
            return

        backups = self._backup_service.list_backups()
        if current_row >= len(backups):
            self.backup_status.setText(self.language_manager.get("settings.backup_select", "Выберите бэкап для восстановления"))
            return

        backup = backups[current_row]
        reply = QMessageBox.question(
            self,
            "Восстановление бэкапа",
            f"Восстановить '{backup.project_name}' из '{backup.name}'?\nТекущие данные будут перезаписаны.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            restore_dir = Path(__file__).resolve().parents[3] / "projects" / backup.project_name
            self._backup_service.restore_backup(backup, restore_dir)
            self.backup_status.setText(
                self.language_manager.get("settings.backup_restored", "Бэкап восстановлен: {name}").format(name=backup.name)
            )
        except Exception as exc:
            self.backup_status.setText(self.language_manager.get("settings.backup_error", "Ошибка восстановления: {error}").format(error=exc))

    def _backup_delete(self) -> None:
        """Delete selected backup."""
        self._init_backup_service()
        current_row = self.backup_list.currentRow()
        if current_row < 0:
            self.backup_status.setText(self.language_manager.get("settings.backup_select", "Выберите бэкап для удаления"))
            return

        backups = self._backup_service.list_backups()
        if current_row >= len(backups):
            return

        backup = backups[current_row]
        reply = QMessageBox.question(
            self,
            "Удаление бэкапа",
            f"Удалить бэкап '{backup.name}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        if self._backup_service.delete_backup(backup):
            self.backup_status.setText(self.language_manager.get("settings.backup_deleted", "Бэкап удалён: {name}").format(name=backup.name))
            self._load_backups()
        else:
            self.backup_status.setText(self.language_manager.get("settings.backup_delete_error", "Ошибка удаления бэкапа"))

    def _backup_auto_before_repair(self) -> None:
        """Create auto-backup before repair operation."""
        self._init_backup_service()
        selected = self._projects_page.projects_list.selectedItems() if hasattr(self, "_projects_page") else []
        if not selected:
            self.backup_status.setText(self.language_manager.get("settings.backup_no_project", "Сначала выберите проект в вкладке Projects"))
            return

        project_name = selected[0].text()
        projects_root = Path(__file__).resolve().parents[3] / "projects"
        project_path = projects_root / project_name

        if not project_path.exists():
            self.backup_status.setText(self.language_manager.get("settings.backup_not_found", "Проект не найден: {name}").format(name=project_name))
            return

        try:
            backup = self._backup_service.auto_backup_before_repair(project_path, project_name)
            if backup:
                self.backup_status.setText(
                    self.language_manager.get("settings.backup_auto_created", "Автоматический бэкап создан: {name}").format(name=backup.name)
                )
                self._load_backups()
            else:
                self.backup_status.setText(self.language_manager.get("settings.backup_auto_failed", "Не удалось создать автobackup"))
        except Exception as exc:
            self.backup_status.setText(self.language_manager.get("settings.backup_error", "Ошибка: {error}").format(error=exc))
