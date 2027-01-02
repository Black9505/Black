"""Diagnostics page widget — system health checks."""

from app.worker.diagnostics import DiagnosticsWorker
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget


class DiagnosticsPage(QWidget):
    """Diagnostics page — system health checks."""

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.diagnostics_worker = None
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title = QLabel(self.language_manager.get("diagnostics.title", "ДИАГНОСТИКА"))
        title.setStyleSheet("font-size: 16pt; font-weight: 700;")
        header.addWidget(title)
        header.addStretch()

        self.run_button = QPushButton(self.language_manager.get("diagnostics.run", "ПУСТИТЬ ДИАГНОСТИКУ"))
        self.run_button.setObjectName("Action")
        self.run_button.clicked.connect(self.run_diagnostics)
        header.addWidget(self.run_button)
        layout.addLayout(header)

        # Summary cards
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(8)

        self.python_status = self._make_status_card("PYTHON", "...")
        self.ollama_status = self._make_status_card("OLLAMA", "...")
        self.gpu_status = self._make_status_card("GPU", "...")
        self.memory_status = self._make_status_card("MEMORY", "...")
        self.cpu_status = self._make_status_card("CPU", "...")
        self.power_status = self._make_status_card("POWER", "...")

        for card in [
            self.python_status,
            self.ollama_status,
            self.gpu_status,
            self.memory_status,
            self.cpu_status,
            self.power_status,
        ]:
            cards_layout.addWidget(card, 1)
        layout.addLayout(cards_layout)

        # Details
        details_title = QLabel(self.language_manager.get("diagnostics.details", "ПОДРОБНОСТИ"))
        details_title.setStyleSheet("font-size: 12pt; font-weight: 600;")
        layout.addWidget(details_title)

        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        self.details_text.setMinimumHeight(0)
        self.details_text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.details_text)

    def _make_status_card(self, title: str, status: str) -> QWidget:
        """Create a small status card widget."""
        card = QFrame()
        card.setObjectName("Card")
        card.setFixedHeight(80)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(12, 8, 12, 8)

        label = QLabel(title)
        label.setStyleSheet("font-size: 9pt; font-weight: 700; color: #8190a6;")
        inner.addWidget(label)

        status_label = QLabel(status)
        status_label.setObjectName("Muted")
        status_label.setWordWrap(True)
        inner.addWidget(status_label)

        return card

    def run_diagnostics(self):
        """Run diagnostics check."""
        self.run_button.setEnabled(False)
        self.run_button.setText(self.language_manager.get("diagnostics.checking", "ПРОВЕРКА..."))
        self.details_text.clear()
        self.details_text.append(self.language_manager.get("diagnostics.running", "Запуск диагностики..."))

        self.diagnostics_worker = DiagnosticsWorker()
        self.diagnostics_worker.completed.connect(self.on_diagnostics_completed)
        self.diagnostics_worker.error.connect(self.on_diagnostics_error)
        self.diagnostics_worker.start()

    def _t(self, key: str, fallback: str = "") -> str:
        """Translate a key using language_manager."""
        return self.language_manager.get(key, fallback)

    def on_diagnostics_completed(self, data: dict):
        """Process diagnostics results."""
        self.run_button.setEnabled(True)
        self.run_button.setText(self._t("diagnostics.run", "ПУСТИТЬ ДИАГНОСТИКУ"))

        lines = []

        # PYTHON
        lines.append("=" * 60)
        lines.append(self._t("diagnostics.title", "PYTHON"))
        lines.append("=" * 60)
        py = data.get("python", {})
        lines.append(f"  {self._t('diagnostics.python_version', 'Version')}: {py.get('version', 'N/A')}")
        lines.append(f"  {self._t('diagnostics.python_implementation', 'Implementation')}: {py.get('implementation', 'N/A')}")
        lines.append(f"  {self._t('diagnostics.python_platform', 'Platform')}: {py.get('platform', 'N/A')}")
        lines.append(f"  {self._t('diagnostics.python_arch', 'Arch')}: {py.get('arch', 'N/A')}")
        lines.append(f"  {self._t('diagnostics.python_executable', 'Executable')}: {py.get('executable', 'N/A')}")
        lines.append("")

        # OLLAMA
        lines.append("=" * 60)
        lines.append(self._t("diagnostics.ollama_models", "OLLAMA"))
        lines.append("=" * 60)
        ol = data.get("ollama", {})
        status_icon = self._status_icon(ol.get("status", "unknown"))
        lines.append(f"  {self._t('diagnostics.ollama_status', 'Status')}: {status_icon} {ol.get('status', 'N/A')}")
        if ol.get("message"):
            lines.append(f"  {self._t('diagnostics.ollama_message', 'Message')}: {ol['message']}")
        lines.append(f"  {self._t('diagnostics.ollama_models', 'Models')}: {ol.get('model_count', 0)} {self._t('diagnostics.ollama_found', 'found')}")
        for model in ol.get("models", [])[:5]:
            lines.append(f"    - {model}")
        if ol.get("target_available"):
            lines.append(f"  {self._t('diagnostics.ollama_target', 'Target model')}: {self._t('diagnostics.ollama_available', 'AVAILABLE')}")
        else:
            lines.append(f"  {self._t('diagnostics.ollama_target', 'Target model')}: {self._t('diagnostics.ollama_not_found', 'NOT FOUND')}")
        lines.append("")

        # GPU
        lines.append("=" * 60)
        lines.append("GPU")
        lines.append("=" * 60)
        gpu = data.get("gpu", {})
        if gpu.get("detected"):
            lines.append(f"  {self._t('diagnostics.gpu_name', 'GPU:')} {gpu.get('name', 'Unknown')}")
            if gpu.get("vram"):
                lines.append(f"  {self._t('diagnostics.gpu_vram', 'VRAM')}: {gpu['vram']}")
            if gpu.get("cuda_available"):
                lines.append(f"  {self._t('diagnostics.gpu_cuda', 'CUDA')}: {self._t('diagnostics.gpu_available', 'Available')}")
            if gpu.get("mps_available"):
                lines.append(f"  {self._t('diagnostics.gpu_mps', 'MPS (Metal)')}: {self._t('diagnostics.gpu_available', 'Available')}")
        else:
            lines.append(f"  {self._t('diagnostics.gpu_no_dedicated', 'No dedicated GPU detected')}")
            lines.append(f"  {self._t('diagnostics.gpu_cpu_fallback', 'AI inference will use CPU (slower)')}")
        lines.append("")

        # MEMORY
        lines.append("=" * 60)
        lines.append(self._t("diagnostics.memory_total", "MEMORY"))
        lines.append("=" * 60)
        mem = data.get("memory", {})
        if mem.get("total_gb"):
            lines.append(f"  {self._t('diagnostics.memory_total', 'Total')}: {mem['total_gb']} GB")
            lines.append(f"  {self._t('diagnostics.memory_available', 'Available')}: {mem.get('available_gb', '?')} GB")
            lines.append(f"  {self._t('diagnostics.memory_used', 'Used')}: {mem.get('used_percent', '?')}%")
        else:
            lines.append(f"  {self._t('diagnostics.memory_unavailable', 'Memory info unavailable')}")
        lines.append("")

        # CPU
        lines.append("=" * 60)
        lines.append("CPU")
        lines.append("=" * 60)
        cpu = data.get("cpu", {})
        lines.append(f"  {self._t('diagnostics.ollama_status', 'Status')}: {cpu.get('name', 'Unknown')}")
        lines.append(f"  {self._t('diagnostics.cpu_cores', 'Cores')}: {cpu.get('cores', '?')} (physical) / {cpu.get('threads', '?')} (logical)")
        if cpu.get("frequency_mhz"):
            lines.append(f"  {self._t('diagnostics.cpu_frequency', 'Frequency')}: {cpu['frequency_mhz'] / 1000:.2f} {self._t('diagnostics.cpu_ghz', 'GHz')}")
        lines.append("")

        # POWER
        lines.append("=" * 60)
        lines.append("POWER")
        lines.append("=" * 60)
        pwr = data.get("power", {})
        if pwr.get("power_status") != "unknown":
            on_battery = pwr.get("is_on_battery", False)
            lines.append(f"  {self._t('diagnostics.ollama_status', 'Status')}: {self._t('diagnostics.power_on_battery', 'On Battery') if on_battery else self._t('diagnostics.power_ac', 'AC Power')}")
            if pwr.get("percentage"):
                lines.append(f"  {self._t('diagnostics.power_charge', 'Charge')}: {pwr['percentage']}%")
            if pwr.get("time_remaining") and pwr["time_remaining"] not in ("unknown", "N/A"):
                lines.append(f"  {self._t('diagnostics.power_time_remaining', 'Time Remaining')}: {pwr['time_remaining']}")
        else:
            lines.append(f"  {self._t('diagnostics.ollama_status', 'Status')}: N/A")
        lines.append("")

        # DISK
        lines.append("=" * 60)
        lines.append("DISK")
        lines.append("=" * 60)
        disk = data.get("disk", {})
        lines.append(f"  {self._t('diagnostics.disk_workspace', 'Workspace')}: {disk.get('workspace', 'N/A')}")
        lines.append(
            f"  {self._t('diagnostics.disk_free', 'Free space')}: {disk.get('workspace_free_gb', '?')} GB"
            f" / {disk.get('workspace_size_gb', '?')} GB"
        )
        if disk.get("projects_size_gb"):
            lines.append(f"  {self._t('diagnostics.disk_projects_size', 'Projects size')}: {disk['projects_size_gb']} GB")
        lines.append("")

        # NETWORK
        lines.append("=" * 60)
        lines.append("NETWORK")
        lines.append("=" * 60)
        net = data.get("network", {})
        lines.append(f"  {self._t('diagnostics.network_hostname', 'Hostname')}: {net.get('hostname', 'N/A')}")
        lines.append(f"  {self._t('diagnostics.network_ollama', 'Ollama local')}: {self._t('diagnostics.status_ok', 'OK') if net.get('ollama_accessible') else self._t('diagnostics.status_no', 'NO')}")
        lines.append(f"  {self._t('diagnostics.network_internet', 'Internet')}: {self._t('diagnostics.status_ok', 'OK') if net.get('internet') else self._t('diagnostics.status_no', 'NO')}")
        lines.append("")

        self.details_text.setPlainText("\n".join(lines))

        # Update status cards
        self._update_card(self.python_status, "PYTHON", "OK", py.get("version", ""))

        # Ollama - show proper status
        ollama_status = ol.get("status", "unknown")
        ollama_detail = ol.get("message", "")
        if ollama_status == "online":
            ollama_detail = f"{ol.get('model_count', 0)} models"
        elif ollama_status in ("offline", "no_requests"):
            ollama_detail = self._t("diagnostics.ollama_not_found", "Not running")
        elif ollama_status == "timeout":
            ollama_detail = self._t("diagnostics.checking", "Timeout")
        self._update_card(
            self.ollama_status,
            "OLLAMA",
            ollama_status,
            ollama_detail,
        )
        self._update_card(
            self.gpu_status,
            "GPU",
            "OK" if gpu.get("detected") else "CPU",
            gpu.get("name", "No GPU") or "CPU Only",
        )
        self._update_card(
            self.memory_status,
            "MEMORY",
            "OK",
            f"{mem.get('total_gb', '?')} GB",
        )
        self._update_card(
            self.cpu_status,
            "CPU",
            "OK",
            cpu.get("name", "Unknown") or "N/A",
        )
        # Power
        pwr_status = pwr.get("power_status", "unknown")
        if pwr_status == "unknown":
            pwr_detail = "N/A"
        elif pwr.get("is_on_battery"):
            pwr_detail = f"{self._t('diagnostics.power_charge', 'Charge')}: {pwr.get('percentage', '?')}%"
        else:
            pwr_detail = self._t('diagnostics.power_ac', 'AC Power')
        self._update_card(
            self.power_status,
            "POWER",
            "OK" if not pwr.get("is_on_battery") else "BATTERY",
            pwr_detail,
        )

    def on_diagnostics_error(self, error: str):
        """Handle diagnostics error."""
        self.run_button.setEnabled(True)
        self.run_button.setText(self._t("diagnostics.run", "ПУСТИТЬ ДИАГНОСТИКУ"))
        self.details_text.setPlainText(self._t("diagnostics.status_error", "Error: {error}").format(error=error))

    def _status_icon(self, status: str) -> str:
        """Return emoji icon for status."""
        icons = {
            "online": "🟢",
            "offline": "🔴",
            "error": "🔴",
            "timeout": "🟡",
            "no_requests": "⚠️",
            "unknown": "❓",
        }
        return icons.get(status, "❓")

    def _update_card(self, card: QWidget, title: str, status: str, detail: str):
        """Update a status card."""
        labels = card.findChildren(QLabel)
        if len(labels) >= 2:
            labels[1].setText(f"{status} — {detail}")
            # Color based on status
            if status.lower() in ("ok", "online"):
                labels[1].setStyleSheet("color: #4ade80;")
            elif status.lower() in ("offline", "error"):
                labels[1].setStyleSheet("color: #f87171;")
            elif status.lower() in ("cpu", "cpu_only"):
                labels[1].setStyleSheet("color: #fbbf24;")
            else:
                labels[1].setStyleSheet("color: #fbbf24;")
