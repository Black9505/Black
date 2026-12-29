"""BLACK AI DEV TEAM — entry point."""
import logging
import sys
import traceback
from pathlib import Path

# Ensure app/ and subpackages are importable before any other imports.
if not getattr(sys, "frozen", False):
    APP_ROOT = Path(__file__).resolve().parent.parent
    # Add project root so 'app.ui', 'app.core' imports work
    if str(APP_ROOT) not in sys.path:
        sys.path.insert(0, str(APP_ROOT))
    _app_dir = APP_ROOT / "app"
    if str(_app_dir) not in sys.path:
        sys.path.insert(0, str(_app_dir))
    _core_dir = _app_dir / "core"
    if str(_core_dir) not in sys.path:
        sys.path.insert(0, str(_core_dir))
    _agents_dir = _app_dir / "agents"
    if str(_agents_dir) not in sys.path:
        sys.path.insert(0, str(_agents_dir))

# Always set up logging — works both frozen and development.
from core.logging_config import setup_logging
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
        pass


sys.excepthook = _unhandled_exception_handler

if not getattr(sys, "frozen", False):
    try:
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QFont

        from app.ui.main_window import MainWindow
        from app.ui.style import STYLE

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
