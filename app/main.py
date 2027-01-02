"""BLACK AI DEV TEAM — entry point."""

import logging
import sys
from pathlib import Path

# Add app directory to sys.path for frozen builds
_app_dir = Path(__file__).resolve().parent
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))

# Centralized path setup — handles both frozen and development modes.
from app.core._path_utils import ensure_dirs, setup_sys_path

setup_sys_path()
ensure_dirs()

# Always set up logging — works both frozen and development.
from app.core.logging_config import setup_logging

setup_logging()


def _unhandled_exception_handler(exc_type, exc_value, exc_tb):
    """Display a friendly error dialog for unhandled exceptions."""
    import traceback as tb

    # Log the full traceback.
    logger = logging.getLogger(__name__)
    logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))

    # Build the error message.
    error_text = (
        "An unexpected error occurred.\n\n"
        "Please report this issue with the details below:\n\n"
        "---\n"
        f"{''.join(tb.format_exception(exc_type, exc_value, exc_tb))}"
        "---"
    )

    # Show in console.
    print("\n" + error_text)

    # If Qt is available, also show a dialog.
    try:
        from PySide6.QtWidgets import QMessageBox

        msg = QMessageBox()
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("Unhandled Error")
        msg.setText("An unexpected error occurred.")
        msg.setDetailedText(error_text)
        msg.exec()
    except Exception:
        # Dialog failed — console output is already available
        pass


sys.excepthook = _unhandled_exception_handler

# --- Application entry point (works both frozen and development) ---
try:
    from app.ui.main_window import MainWindow
    from app.ui.style import STYLE
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    def main():
        qt_app = QApplication(sys.argv)
        qt_app.setStyle("Fusion")
        qt_app.setFont(QFont("Segoe UI", 10))
        qt_app.setStyleSheet(STYLE)

        window = MainWindow()
        window.show()
        sys.exit(qt_app.exec())

    main()
except ImportError as exc:
    print("=" * 60)
    print("ERROR: Required GUI library is not installed.")
    print("=" * 60)
    print(f"\nImport error: {exc}")
    print("\nInstall PySide6 to run the application:")
    print("    pip install PySide6>=6.6,<7")
    print("\nOr install all dependencies:")
    print("    pip install -e .")
    print("=" * 60)
    sys.exit(1)
