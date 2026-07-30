from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from src.ui.styles import (
    ACCENT, BORDER, BORDER_STRONG, CARD_BG, FONT_HEADER, FONT_ICON, FONT_MONO,
    SECTION_TITLE, TEXT_BRIGHT, TEXT_LABEL, TEXT_PRIMARY, TEXT_SECONDARY, TEXT_TERTIARY,
)

_ICON_NAMES = {
    'block': 'f08c', 'check_circle': 'f0be', 'close': 'e5cd', 'computer': 'e31e',
    'cookie': 'eaac', 'crop_square': 'e3c6', 'description': 'e873', 'dns': 'e875',
    'error': 'f8b6', 'gpp_good': 'f013', 'gpp_maybe': 'f014', 'home': 'e9b2',
    'hub': 'e9f4', 'language': 'ea07', 'lock': 'e899', 'lock_open': 'e898',
    'menu': 'e5d2', 'public': 'e80b', 'radio_button_checked': 'e837',
    'radio_button_unchecked': 'e836', 'remove': 'e15b', 'search': 'ef7a',
    'sensors': 'e51e', 'settings': 'e8b8', 'shield': 'e9e0', 'shield_lock': 'f686',
    'swap_calls': 'e0d7', 'sync': 'e627', 'theater_comedy': 'ea66',
}


def icon_char(name: str) -> str:
    code = _ICON_NAMES.get(name)
    return chr(int(code, 16)) if code else '?'


class IconLabel(QLabel):
    def __init__(self, name: str, size: int = 20, color: str = ACCENT):
        super().__init__(icon_char(name))
        self.setStyleSheet(f"font-family: '{FONT_ICON}'; font-size: {size}px; color: {color}; background: transparent;")

    def set_icon(self, name: str) -> None:
        self.setText(icon_char(name))

    def set_color(self, color: str, size: int | None = None) -> None:
        size_part = f'font-size: {size}px; ' if size else ''
        self.setStyleSheet(f"font-family: '{FONT_ICON}'; {size_part}color: {color}; background: transparent;")


class Panel(QFrame):
    def __init__(self, title: str, subtitle: str = ''):
        super().__init__()
        self.setStyleSheet(f'Panel {{ background: {CARD_BG}; border: 1px solid {BORDER}; border-radius: 2px; }}')
        # Panels size to their contents; without this they get squeezed by the
        # surrounding layout and their children overlap.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 20)
        layout.setSpacing(6)
        heading = QLabel(f'† {title.upper()}')
        heading.setStyleSheet(SECTION_TITLE + ' border-bottom: 2px solid rgba(208,206,202,.22); padding-bottom: 8px;')
        layout.addWidget(heading)
        if subtitle:
            detail = QLabel(subtitle)
            detail.setWordWrap(True)
            detail.setStyleSheet(f'color: {TEXT_SECONDARY}; font-size: 11.5px; background: transparent;')
            layout.addWidget(detail)
        self.content = QVBoxLayout()
        self.content.setContentsMargins(0, 12, 0, 0)
        self.content.setSpacing(10)
        layout.addLayout(self.content)


def force_plain_text(root: QWidget) -> None:
    """Stop every label under `root` from interpreting its text as rich text.

    Qt labels default to AutoText, so a string that merely looks like HTML gets
    rendered as markup. Much of what this app displays — relay nicknames, Tor
    and resolver log lines, resolved domains — is attacker-influenceable, and a
    security tool must not let remote input restyle or hide its own status.
    """
    for label in root.findChildren(QLabel):
        label.setTextFormat(Qt.TextFormat.PlainText)


def page_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(
        f"color: {TEXT_BRIGHT}; font-family: '{FONT_HEADER}', serif; font-size: 19px;"
        f" font-weight: 800; letter-spacing: 0.06em; background: transparent;"
    )
    return label


def table_widget(headers: list[str], stretch_column: int = 0):
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget

    table = QTableWidget()
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    header = table.horizontalHeader()
    for index in range(len(headers)):
        mode = QHeaderView.ResizeMode.Stretch if index == stretch_column else QHeaderView.ResizeMode.ResizeToContents
        header.setSectionResizeMode(index, mode)
    header.setHighlightSections(False)
    table.verticalHeader().setVisible(False)
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    table.setStyleSheet(
        'QTableCornerButton::section { background: #17151e; border: none; }'
        f" QTableWidget {{ font-family: '{FONT_MONO}'; font-size: 12px; }}"
    )
    return table


class StatusDot(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(11, 11)
        self._active = False

    def set_status(self, active: bool, color: str | None = None):
        self._active = active
        c = color or (ACCENT if active else TEXT_TERTIARY)
        self.setStyleSheet(f'background: {c}; border: 2px solid rgba(208,206,202,.25); border-radius: 5px;')


class PrimaryButton(QPushButton):
    def __init__(self, text: str, filled: bool = True, accent: str = ACCENT):
        super().__init__(text)
        self.setMinimumHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        background = '#040404' if filled else 'transparent'
        text_color = TEXT_BRIGHT if filled else accent
        self.setStyleSheet(f'''
            QPushButton {{
                background: {background}; color: {text_color};
                border: 1px double {BORDER_STRONG}; border-radius: 2px;
                font-family: '{FONT_HEADER}', serif; font-size: 12.5px; font-weight: 700; letter-spacing: 0.22em;
            }}
            QPushButton:hover {{ background: #000000; }}
            QPushButton:disabled {{ border-color: rgba(208,206,202,.09); color: {TEXT_TERTIARY}; }}
        ''')


class ToggleSwitch(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked: bool = False, enabled: bool = True):
        super().__init__()
        self.setFixedSize(46, 22)
        self._checked = checked
        self._enabled = enabled
        if enabled:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def is_checked(self) -> bool:
        return self._checked

    def set_checked(self, checked: bool) -> None:
        self._checked = checked
        self.update()

    def set_enabled_visual(self, enabled: bool) -> None:
        self._enabled = enabled
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ForbiddenCursor)
        self.update()

    def mousePressEvent(self, event):
        if self._enabled:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)

    def paintEvent(self, event):
        from PySide6.QtGui import QColor, QPainter
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor(ACCENT if (self._checked and self._enabled) else '#2a2a2a')
        if not self._enabled:
            track = QColor('#1c1c1c')
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(0, 0, 46, 22, 1, 1)
        knob = QColor('#e6e4e0' if self._enabled else '#555')
        painter.setBrush(knob)
        x = 25 if self._checked else 3
        painter.drawRoundedRect(x, 3, 16, 16, 0, 0)


def metric(layout: QVBoxLayout, label: str) -> QLabel:
    row = QHBoxLayout()
    name = QLabel(label)
    name.setStyleSheet(f"color: {TEXT_LABEL}; font-family: '{FONT_HEADER}', serif; font-size: 10px; font-weight: 700; letter-spacing: 0.2em; text-transform: uppercase; background: transparent;")
    value = QLabel('-')
    value.setStyleSheet(f'color: {TEXT_PRIMARY}; font-size: 13px; background: transparent;')
    value.setAlignment(Qt.AlignmentFlag.AlignRight)
    row.addWidget(name)
    row.addWidget(value, 1)
    layout.addLayout(row)
    return value
