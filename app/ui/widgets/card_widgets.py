"""Card and title widget factories for BLACK AI DEV TEAM pages.

Provides reusable styled card widgets and page title widgets to reduce
code duplication across page modules.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QFrame, QVBoxLayout, QWidget

# Common style constants
TITLE_STYLE: str = "font-size: 14pt; font-weight: 700;"
CARD_TITLE_STYLE: str = "font-size: 13pt; font-weight: 700;"
STATUS_STYLE: str = "font-size: 9pt; font-weight: 700; color: #8190a6;"


def create_card(
    title: str,
    description: str,
    fixed_height: int = 80,
    title_style: str = CARD_TITLE_STYLE,
) -> QFrame:
    """Create a styled card widget with title and description.

    Parameters
    ----------
    title : str
        Card title text.
    description : str
        Card description text.
    fixed_height : int, optional
        Fixed height of the card. Defaults to 80.
    title_style : str, optional
        Qt stylesheet for the title label. Defaults to CARD_TITLE_STYLE.

    Returns
    -------
    QFrame
        A styled card widget ready to be added to a layout.
    """
    frame = QFrame()
    frame.setObjectName("Card")
    frame.setFixedHeight(fixed_height)
    box = QVBoxLayout(frame)
    box.setContentsMargins(18, 16, 18, 16)
    box.setSpacing(6)

    name_label = QLabel(title)
    name_label.setStyleSheet(title_style)
    detail_label = QLabel(description)
    detail_label.setObjectName("Muted")
    detail_label.setWordWrap(True)

    box.addWidget(name_label)
    box.addWidget(detail_label)
    return frame


def create_simple_card(title: str, description: str) -> QWidget:
    """Create a simple card widget without fixed height.

    Parameters
    ----------
    title : str
        Card title text.
    description : str
        Card description text.

    Returns
    -------
    QWidget
        A simple card widget with QVBoxLayout.
    """
    frame = QWidget()
    box = QVBoxLayout(frame)
    box.setContentsMargins(18, 16, 18, 16)
    box.setSpacing(6)

    name_label = QLabel(title)
    name_label.setStyleSheet(CARD_TITLE_STYLE)
    detail_label = QLabel(description)
    detail_label.setObjectName("Muted")
    detail_label.setWordWrap(True)

    box.addWidget(name_label)
    box.addWidget(detail_label)
    return frame


def create_page_title(text: str) -> QLabel:
    """Create a styled page title label.

    Parameters
    ----------
    text : str
        Title text.

    Returns
    -------
    QLabel
        A styled label for page titles.
    """
    label = QLabel(text)
    label.setObjectName("PageTitle")
    label.setStyleSheet(TITLE_STYLE)
    return label


def create_status_card(title: str, status: str) -> QFrame:
    """Create a status card with styled title and status text.

    Parameters
    ----------
    title : str
        Status title text.
    status : str
        Status description text.

    Returns
    -------
    QFrame
        A styled card widget for displaying status information.
    """
    card = QFrame()
    card.setObjectName("Card")
    card.setFixedHeight(80)
    inner = QVBoxLayout(card)
    inner.setContentsMargins(12, 8, 12, 8)

    label = QLabel(title)
    label.setStyleSheet(STATUS_STYLE)
    status_label = QLabel(status)
    status_label.setObjectName("Muted")
    status_label.setWordWrap(True)

    inner.addWidget(label)
    inner.addWidget(status_label)
    return card


__all__ = [
    "TITLE_STYLE",
    "CARD_TITLE_STYLE",
    "STATUS_STYLE",
    "create_card",
    "create_simple_card",
    "create_page_title",
    "create_status_card",
]
