"""Settings page widget."""
from PySide6.QtWidgets import (
    QLabel,
    QComboBox,
    QVBoxLayout,
    QWidget,
)


class SettingsPage(QWidget):
    """Settings page — language selection."""

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.settings_language_label = QLabel()
        self.settings_language_label.setObjectName("PageTitle")
        layout.addWidget(self.settings_language_label)

        self.language_combo = QComboBox()
        self.language_combo.setMinimumWidth(240)
        self.language_combo.addItem("Русский", "ru")
        self.language_combo.addItem("English", "en")
        layout.addWidget(self.language_combo)

        self.settings_status = QLabel("")
        self.settings_status.setObjectName("Muted")
        layout.addWidget(self.settings_status)

        layout.addStretch()

    def get_current_language(self):
        return self.language_combo.currentData()

    def set_current_language(self, language):
        index = self.language_combo.findData(language)
        if index >= 0:
            self.language_combo.setCurrentIndex(index)
