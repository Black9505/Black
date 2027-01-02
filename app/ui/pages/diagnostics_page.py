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

    def on_diagnostics_completed(self, data: dict):
        """Process diagnostics results."""
        self.run_button.setEnabled(True)
        self.run_button.setText(self.language_manager.get("diagnostics.run", "ПУСТИТЬ ДИАГНОСТИКУ"))

        # Determine language
        lang = "ru" if "diagnostics.run" in self.language_manager._translations else "en"

        # Translation tables
        if lang == "ru":
            T = {
                "PYTHON": "PYTHON",
                "OLLAMA": "OLLAMA",
                "GPU": "GPU",
                "MEMORY": "ПАМЯТЬ",
                "CPU": "CPU",
                "POWER": "ПИТАНИЕ",
                "DISK": "ДИСК",
                "NETWORK": "СЕТЬ",
                "Version": "Версия",
                "Implementation": "Реализация",
                "Platform": "Платформа",
                "Arch": "Архитектура",
                "Executable": "Исполняемый файл",
                "Status": "Статус",
                "Message": "Сообщение",
                "Models": "Модели",
                "found": "найдено",
                "Target model": "Целевая модель",
                "AVAILABLE": "ДОСТУПНА",
                "NOT FOUND": "НЕ НАЙДЕНА",
                "GPU:": "GPU:",
                "VRAM": "Видеопамять",
                "CUDA": "CUDA",
                "Available": "Доступно",
                "MPS (Metal)": "MPS (Metal)",
                "No dedicated GPU detected": "Выделенный GPU не обнаружен",
                "AI inference will use CPU (slower)": "AI-инференс будет использовать CPU (медленнее)",
                "Total": "Всего",
                "Available": "Доступно",
                "Used": "Использовано",
                "Memory info unavailable": "Информация о памяти недоступна",
                "Workspace": "Рабочая область",
                "Free space": "Свободно",
                "Projects size": "Размер проектов",
                "Hostname": "Имя хоста",
                "Ollama local": "Ollama локально",
                "Internet": "Интернет",
                "OK": "OK",
                "NO": "НЕТ",
                "Error": "Ошибка",
                "Running diagnostics...": "Запуск диагностики...",
                "Cores": "Ядра",
                "Threads": "Потоки",
                "Frequency": "Частота",
                "GHz": "ГГц",
                "On Battery": "От батареи",
                "AC Power": "От сети",
                "Charge": "Заряд",
                "Time Remaining": "Время работы",
            }
        else:
            T = {
                "PYTHON": "PYTHON",
                "OLLAMA": "OLLAMA",
                "GPU": "GPU",
                "MEMORY": "MEMORY",
                "CPU": "CPU",
                "POWER": "POWER",
                "DISK": "DISK",
                "NETWORK": "NETWORK",
                "Version": "Version",
                "Implementation": "Implementation",
                "Platform": "Platform",
                "Arch": "Arch",
                "Executable": "Executable",
                "Status": "Status",
                "Message": "Message",
                "Models": "Models",
                "found": "found",
                "Target model": "Target model",
                "AVAILABLE": "AVAILABLE",
                "NOT FOUND": "NOT FOUND",
                "GPU:": "GPU:",
                "VRAM": "VRAM",
                "CUDA": "CUDA",
                "Available": "Available",
                "MPS (Metal)": "MPS (Metal)",
                "No dedicated GPU detected": "No dedicated GPU detected",
                "AI inference will use CPU (slower)": "AI inference will use CPU (slower)",
                "Total": "Total",
                "Available": "Available",
                "Used": "Used",
                "Memory info unavailable": "Memory info unavailable",
                "Workspace": "Workspace",
                "Free space": "Free space",
                "Projects size": "Projects size",
                "Hostname": "Hostname",
                "Ollama local": "Ollama local",
                "Internet": "Internet",
                "OK": "OK",
                "NO": "NO",
                "Error": "Error",
                "Running diagnostics...": "Running diagnostics...",
                "Cores": "Cores",
                "Threads": "Threads",
                "Frequency": "Frequency",
                "GHz": "GHz",
                "On Battery": "On Battery",
                "AC Power": "AC Power",
                "Charge": "Charge",
                "Time Remaining": "Time Remaining",
            }

        lines = []

        # PYTHON
        lines.append("=" * 60)
        lines.append(T["PYTHON"])
        lines.append("=" * 60)
        py = data.get("python", {})
        lines.append(f"  {T['Version']}: {py.get('version', 'N/A')}")
        lines.append(f"  {T['Implementation']}: {py.get('implementation', 'N/A')}")
        lines.append(f"  {T['Platform']}: {py.get('platform', 'N/A')}")
        lines.append(f"  {T['Arch']}: {py.get('arch', 'N/A')}")
        lines.append(f"  {T['Executable']}: {py.get('executable', 'N/A')}")
        lines.append("")

        # OLLAMA
        lines.append("=" * 60)
        lines.append(T["OLLAMA"])
        lines.append("=" * 60)
        ol = data.get("ollama", {})
        status_icon = self._status_icon(ol.get("status", "unknown"))
        lines.append(f"  {T['Status']}: {status_icon} {ol.get('status', 'N/A')}")
        if ol.get("message"):
            lines.append(f"  {T['Message']}: {ol['message']}")
        lines.append(f"  {T['Models']}: {ol.get('model_count', 0)} {T['found']}")
        for model in ol.get("models", [])[:5]:
            lines.append(f"    - {model}")
        if ol.get("target_available"):
            lines.append(f"  {T['Target model']}: {T['AVAILABLE']}")
        else:
            lines.append(f"  {T['Target model']}: {T['NOT FOUND']}")
        lines.append("")

        # GPU
        lines.append("=" * 60)
        lines.append(T["GPU"])
        lines.append("=" * 60)
        gpu = data.get("gpu", {})
        if gpu.get("detected"):
            lines.append(f"  {T['GPU:']} {gpu.get('name', 'Unknown')}")
            if gpu.get("vram"):
                lines.append(f"  {T['VRAM']}: {gpu['vram']}")
            if gpu.get("cuda_available"):
                lines.append(f"  {T['CUDA']}: {T['Available']}")
            if gpu.get("mps_available"):
                lines.append(f"  {T['MPS (Metal)']}: {T['Available']}")
        else:
            lines.append(f"  {T['No dedicated GPU detected']}")
            lines.append(f"  {T['AI inference will use CPU (slower)']}")
        lines.append("")

        # MEMORY
        lines.append("=" * 60)
        lines.append(T["MEMORY"])
        lines.append("=" * 60)
        mem = data.get("memory", {})
        if mem.get("total_gb"):
            lines.append(f"  {T['Total']}: {mem['total_gb']} GB")
            lines.append(f"  {T['Available']}: {mem.get('available_gb', '?')} GB")
            lines.append(f"  {T['Used']}: {mem.get('used_percent', '?')}%")
        else:
            lines.append(f"  {T['Memory info unavailable']}")
        lines.append("")

        # CPU
        lines.append("=" * 60)
        lines.append(T["CPU"])
        lines.append("=" * 60)
        cpu = data.get("cpu", {})
        lines.append(f"  {T['Status']}: {cpu.get('name', 'Unknown')}")
        lines.append(f"  {T['Cores']}: {cpu.get('cores', '?')} (physical) / {cpu.get('threads', '?')} (logical)")
        if cpu.get("frequency_mhz"):
            lines.append(f"  {T['Frequency']}: {cpu['frequency_mhz'] / 1000:.2f} {T['GHz']}")
        lines.append("")

        # POWER
        lines.append("=" * 60)
        lines.append(T["POWER"])
        lines.append("=" * 60)
        pwr = data.get("power", {})
        if pwr.get("power_status") != "unknown":
            on_battery = pwr.get("is_on_battery", False)
            lines.append(f"  {T['Status']}: {T['On Battery'] if on_battery else T['AC Power']}")
            if pwr.get("percentage"):
                lines.append(f"  {T['Charge']}: {pwr['percentage']}%")
            if pwr.get("time_remaining") and pwr["time_remaining"] not in ("unknown", "N/A"):
                lines.append(f"  {T['Time Remaining']}: {pwr['time_remaining']}")
        else:
            lines.append(f"  {T['Status']}: N/A")
        lines.append("")

        # DISK
        lines.append("=" * 60)
        lines.append(T["DISK"])
        lines.append("=" * 60)
        disk = data.get("disk", {})
        lines.append(f"  {T['Workspace']}: {disk.get('workspace', 'N/A')}")
        lines.append(
            f"  {T['Free space']}: {disk.get('workspace_free_gb', '?')} GB"
            f" / {disk.get('workspace_size_gb', '?')} GB"
        )
        if disk.get("projects_size_gb"):
            lines.append(f"  {T['Projects size']}: {disk['projects_size_gb']} GB")
        lines.append("")

        # NETWORK
        lines.append("=" * 60)
        lines.append(T["NETWORK"])
        lines.append("=" * 60)
        net = data.get("network", {})
        lines.append(f"  {T['Hostname']}: {net.get('hostname', 'N/A')}")
        lines.append(f"  {T['Ollama local']}: {T['OK'] if net.get('ollama_accessible') else T['NO']}")
        lines.append(f"  {T['Internet']}: {T['OK'] if net.get('internet') else T['NO']}")
        lines.append("")

        self.details_text.setPlainText("\n".join(lines))

        # Update status cards
        self._update_card(self.python_status, "PYTHON", "OK", py.get("version", ""))
        
        # Ollama - show proper status
        ollama_status = ol.get("status", "unknown")
        ollama_detail = ol.get("message", "")
        if ollama_status == "online":
            ollama_detail = f"{ol.get('model_count', 0)} {T['models'] if lang == 'ru' else 'models'}"
        elif ollama_status in ("offline", "no_requests"):
            ollama_detail = "Не запущена" if lang == "ru" else "Not running"
        elif ollama_status == "timeout":
            ollama_detail = "Таймаут" if lang == "ru" else "Timeout"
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
            pwr_detail = f"{T['On Battery']} {pwr.get('percentage', '?')}%"
        else:
            pwr_detail = T["AC Power"]
        self._update_card(
            self.power_status,
            "POWER",
            "OK" if not pwr.get("is_on_battery") else "BATTERY",
            pwr_detail,
        )

    def on_diagnostics_error(self, error: str):
        """Handle diagnostics error."""
        self.run_button.setEnabled(True)
        self.run_button.setText(self.language_manager.get("diagnostics.run", "ПУСТИТЬ ДИАГНОСТИКУ"))
        lang = "ru" if "diagnostics.run" in self.language_manager._translations else "en"
        if lang == "ru":
            self.details_text.setPlainText(f"Ошибка: {error}")
        else:
            self.details_text.setPlainText(f"Error: {error}")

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
