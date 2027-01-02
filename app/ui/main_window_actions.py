"""Helper functions extracted from MainWindow to reduce God-class size.

This module contains:
- Hotkey handlers (_on_hotkey_save, _on_hotkey_tests, _on_hotkey_build)
- Notification system (add_notification, _show_notifications, _clear_notifications)
- closeEvent logic
- Update checking and dialog
"""

from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

logger = logging.getLogger(__name__)


def on_hotkey_save(main_window) -> None:
    """Handle Ctrl+S: save current chat session."""
    try:
        if main_window.chat_service and main_window.chat_session_manager:
            chat_history = main_window.chat_history.toPlainText()
            session_name = "autosave"
            result = main_window.chat_service.save_session(chat_history, session_name)
            if result.get("success"):
                logger.info("Session saved via Ctrl+S")
    except Exception as exc:
        logger.warning("Hotkey save failed: %s", exc)


def on_hotkey_tests(main_window) -> None:
    """Handle Ctrl+R: run project tests."""
    try:
        if main_window.current_page != "Projects":
            main_window.open_page("Projects")
        main_window.run_project_tests()
    except Exception as exc:
        logger.warning("Hotkey tests failed: %s", exc)


def on_hotkey_build(main_window) -> None:
    """Handle Ctrl+B: open build center."""
    try:
        main_window.open_page("Build Center")
    except Exception as exc:
        logger.warning("Hotkey build failed: %s", exc)


def add_notification(main_window, message: str, icon: str = "ℹ️", category: str = "general") -> None:
    """Add a notification message to the real notification system."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    with main_window._notification_lock:
        main_window._notification_history.append({
            "timestamp": timestamp,
            "icon": icon,
            "message": message,
            "category": category,
        })
        main_window.notification_count += 1
        show = main_window.notification_count > 0

    if show:
        main_window.notifications_btn.setStyleSheet("""
            QPushButton#NotificationsBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #1e3a8a, stop:1 #1e293b);
                color: #60a5fa;
                border: 2px solid #3b82f6;
                border-radius: 16px;
            }
            QPushButton#NotificationsBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #2563eb, stop:1 #1e3a8a);
                color: #bfdbfe;
            }
        """)


def show_notifications_dialog(main_window) -> None:
    """Show notifications dialog with real history."""
    dialog = QDialog(main_window)
    dialog.setWindowTitle(main_window.language_manager.get("notifications.title", "Notifications"))
    dialog.resize(450, 400)
    layout = QVBoxLayout(dialog)

    title = QLabel(main_window.language_manager.get("notifications.title", "Notifications"))
    title.setObjectName("PageTitle")
    layout.addWidget(title)

    summary = QLabel(
        main_window.language_manager.get("notifications.count", "Total: {count} notifications")
        .format(count=len(main_window._notification_history))
    )
    summary.setObjectName("Muted")
    layout.addWidget(summary)

    notif_list = QListWidget()
    if not main_window._notification_history:
        notif_list.addItem(main_window.language_manager.get("notifications.empty", "No notifications yet"))
    else:
        for notif in reversed(main_window._notification_history):
            timestamp = notif.get("timestamp", "")
            icon = notif.get("icon", "ℹ️")
            message = notif.get("message", "")
            notif_list.addItem(f"[{timestamp}] {icon} {message}")
    notif_list.setMinimumHeight(250)
    layout.addWidget(notif_list)

    clear_btn = QPushButton(main_window.language_manager.get("notifications.clear", "Clear All"))
    clear_btn.setObjectName("Action")
    clear_btn.clicked.connect(lambda: _clear_notifications(main_window, dialog))
    layout.addWidget(clear_btn)

    dialog.exec()


def _clear_notifications(main_window, dialog=None) -> None:
    """Clear all notifications."""
    with main_window._notification_lock:
        main_window._notification_history.clear()
        main_window.notification_count = 0
        main_window.notifications_btn.setStyleSheet("")
    if dialog is not None:
        dialog.close()


def check_for_updates_async(main_window) -> None:
    """Check for updates asynchronously (called via QTimer)."""
    try:
        from app.core.updater import UpdateChecker
        checker = UpdateChecker()
        latest = checker.get_latest_release()
        if latest and latest.is_available():
            main_window.show_update_dialog(latest)
    except Exception as exc:
        logger.warning("Update check failed: %s", exc)


def show_update_dialog(main_window, update) -> None:
    """Show update available dialog."""
    dialog = QDialog(main_window)
    dialog.setWindowTitle(f"Доступно обновление {update.version}")
    dialog.resize(500, 350)
    layout = QVBoxLayout(dialog)

    title = QLabel(f"🎉 Доступна новая версия: v{update.version}")
    title.setObjectName("PageTitle")
    layout.addWidget(title)

    body = QLabel(update.description)
    body.setWordWrap(True)
    layout.addWidget(body)

    download_btn = QPushButton("СКАЧАТЬ И УСТАНОВИТЬ")
    download_btn.setObjectName("Action")
    download_btn.clicked.connect(lambda: _download_update(main_window, update, dialog))
    layout.addWidget(download_btn)

    cancel_btn = QPushButton("ПОЗЖЕ")
    cancel_btn.setObjectName("Muted")
    cancel_btn.clicked.connect(dialog.close)
    layout.addWidget(cancel_btn)

    dialog.exec()


def _download_update(main_window, update, dialog) -> None:
    """Download and install update."""
    import requests
    from pathlib import Path

    try:
        download_url = None
        for asset in update.release.get("assets", []):
            if asset["name"].endswith(".exe"):
                download_url = asset["browser_download_url"]
                break

        if not download_url:
            QMessageBox.critical(main_window, "Ошибка", "Не найдено EXE-файла в релизе")
            dialog.close()
            return

        # Download to temp
        temp_path = Path.home() / "AppData" / "Local" / "Temp" / f"BLACK_AI_v{update.version}.exe"
        temp_path.parent.mkdir(parents=True, exist_ok=True)

        QMessageBox.information(
            main_window,
            "Скачивание",
            f"Скачивание v{update.version}...\n\n"
            f"Открывается страница релиза для ручного скачивания.",
        )

        # Open browser for download
        import webbrowser
        webbrowser.open(download_url)
        dialog.close()

    except Exception as exc:
        QMessageBox.critical(main_window, "Ошибка", f"Ошибка скачивания: {exc}")
        dialog.close()


def close_event_handler(main_window, event) -> None:
    """Handle window close event — check for active background tasks."""
    active_tasks = []

    workers = (
        ("EXE build", "exe_build_worker"),
        ("Project tests", "_test_worker"),
        ("Project auto-repair", "repair_worker"),
        ("AI Team", "team_worker"),
        ("Project export", "team_export_worker"),
        ("AI Chat", "chat_worker"),
        ("Ollama health check", "ollama_worker"),
    )

    with main_window._worker_lock:
        for label, attribute in workers:
            worker = getattr(main_window, attribute, None)
            if worker is None:
                continue
            try:
                if worker.isRunning():
                    active_tasks.append(label)
            except RuntimeError:
                continue

    if active_tasks:
        dialog = QMessageBox(main_window)
        dialog.setIcon(QMessageBox.Warning)
        dialog.setWindowTitle(main_window.language_manager.get("close.tasks_title", "Active Tasks"))
        dialog.setText(
            main_window.language_manager.get("close.tasks_body", "The following tasks are still running:")
            + chr(10) * 2
            + chr(10).join(active_tasks)
        )
        dialog.setStandardButtons(QMessageBox.Cancel | QMessageBox.Ok)
        dialog.button(QMessageBox.Ok).setText(main_window.language_manager.get("close.force_exit", "Force Exit"))
        dialog.setDefaultButton(QMessageBox.Cancel)

        result = dialog.exec()
        if result == QMessageBox.Cancel:
            event.ignore()
            return

    event.accept()
