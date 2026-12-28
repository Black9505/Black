"""BLACK AI DEV TEAM — entry point."""
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    APP_ROOT = Path(__file__).resolve().parent.parent
    # Ensure app/ and subpackages are importable.
    _app_dir = APP_ROOT / "app"
    if str(_app_dir) not in sys.path:
        sys.path.insert(0, str(_app_dir))
    _core_dir = _app_dir / "core"
    if str(_core_dir) not in sys.path:
        sys.path.insert(0, str(_core_dir))
    _agents_dir = _app_dir / "agents"
    if str(_agents_dir) not in sys.path:
        sys.path.insert(0, str(_agents_dir))

    from core.logging_config import setup_logging
    setup_logging()

    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFont

    from ui.main_window import MainWindow
    from ui.style import STYLE

    def main():
        qt_app = QApplication(sys.argv)
        qt_app.setStyle("Fusion")
        qt_app.setFont(QFont("Segoe UI", 10))
        qt_app.setStyleSheet(STYLE)

        window = MainWindow()
        window.show()
        sys.exit(qt_app.exec())

    if __name__ == "__main__":
        main()
