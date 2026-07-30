from collections import deque
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from src.ui.components import page_title
from src.ui.styles import ACCENT, CARD_BG, ERROR, FONT_LOG, INFO, SUCCESS, TEXT_PRIMARY, TEXT_SECONDARY, WARN


LEVEL_COLORS = {'ok': SUCCESS, 'notice': INFO, 'info': INFO, 'warn': WARN, 'err': ERROR}
FILTERS = ['all', 'notice', 'warn', 'err']
MAX_LINES = 800


class LogStream(QWidget):
    """One scrollback buffer with a level filter. Kept in memory only."""

    def __init__(self, empty_text: str):
        super().__init__()
        self._entries: deque = deque(maxlen=MAX_LINES)
        self._filter = 'all'
        self._empty_text = empty_text

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        bar = QHBoxLayout()
        self._count = QLabel('0 events')
        self._count.setStyleSheet(f'color: {TEXT_SECONDARY}; font-size: 11.5px; background: transparent;')
        bar.addWidget(self._count)
        bar.addStretch()
        self._chips = {}
        for key in FILTERS:
            chip = QPushButton(key.upper())
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda checked, k=key: self._set_filter(k))
            bar.addWidget(chip)
            self._chips[key] = chip
        clear = QPushButton('CLEAR')
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self.clear)
        bar.addWidget(clear)
        layout.addLayout(bar)

        self.editor = QPlainTextEdit()
        self.editor.setReadOnly(True)
        font = QFont(FONT_LOG)
        font.setPointSize(11)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.editor.setFont(font)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setStyleSheet(f'''
            QPlainTextEdit {{
                background: {CARD_BG}; color: {TEXT_PRIMARY};
                border: 1px solid rgba(208, 206, 202, 0.16); border-radius: 2px; padding: 14px;
                selection-background-color: rgba(208, 206, 202, 0.16);
            }}
        ''')
        layout.addWidget(self.editor)
        self._update_chips()
        self._render()

    def append(self, message: str, level: str = 'notice', timestamp: str = '') -> None:
        self._entries.append((timestamp or datetime.now().strftime('%H:%M:%S'), level, message))
        self._render()

    def clear(self) -> None:
        self._entries.clear()
        self._render()

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._update_chips()
        self._render()

    def _update_chips(self) -> None:
        for key, chip in self._chips.items():
            active = key == self._filter
            color = LEVEL_COLORS.get(key, ACCENT) if key != 'all' else ACCENT
            chip.setStyleSheet(f'''
                QPushButton {{
                    padding: 6px 12px; border-radius: 2px; font-size: 10.5px; letter-spacing: 0.1em;
                    border: 1px solid {color if active else 'rgba(208,206,202,.14)'};
                    background: {'#040404' if active else 'transparent'};
                    color: {color if active else TEXT_SECONDARY};
                }}
            ''')

    def _render(self) -> None:
        visible = [
            entry for entry in self._entries
            if self._filter == 'all' or entry[1] == self._filter
            or (self._filter == 'notice' and entry[1] in ('info', 'ok'))
        ]
        self._count.setText(f'{len(visible)} events')
        if not visible:
            self.editor.setPlainText(self._empty_text)
            return
        lines = [
            f'{ts}  {level.upper():>6}  {message}'
            for ts, level, message in visible
        ]
        at_bottom = self.editor.verticalScrollBar().value() >= self.editor.verticalScrollBar().maximum() - 4
        self.editor.setPlainText('\n'.join(lines))
        if at_bottom:
            self.editor.moveCursor(QTextCursor.MoveOperation.End)


class LogViewer(QWidget):
    """Two live streams: what Tor reports, and what the DNS resolver reports."""

    def __init__(self):
        super().__init__()
        self.setStyleSheet('LogViewer { background: #070707; }')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.addWidget(page_title('LOGS'))
        header.addStretch()
        note = QLabel('Live from the local daemons · kept in memory only, never written to disk')
        note.setStyleSheet(f'color: {TEXT_SECONDARY}; font-size: 11px; background: transparent;')
        header.addWidget(note)
        layout.addLayout(header)

        self.tor_stream = LogStream('Waiting for Tor events — connect to start the daemon.')
        self.dns_stream = LogStream('Waiting for resolver events — connect to start DNSCrypt.')
        self.app_stream = LogStream('No activity recorded')

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(self.tor_stream, 'TOR NETWORK')
        tabs.addTab(self.dns_stream, 'DNSCRYPT')
        tabs.addTab(self.app_stream, 'APP')
        tabs.setStyleSheet(f'''
            QTabWidget::pane {{ border: none; }}
            QTabBar::tab {{
                background: transparent; color: {TEXT_SECONDARY}; padding: 9px 18px;
                border: 1px solid transparent; border-bottom: 2px solid transparent;
                font-size: 11px; letter-spacing: 0.14em;
            }}
            QTabBar::tab:selected {{ color: {ACCENT}; border-bottom-color: {ACCENT}; }}
            QTabBar::tab:hover {{ color: {TEXT_PRIMARY}; }}
        ''')
        layout.addWidget(tabs)

    def append(self, message: str, level: str = 'info') -> None:
        """App-level activity (privileged actions, service control)."""
        self.app_stream.append(message, level)

    def append_network(self, source: str, level: str, message: str, timestamp: str = '') -> None:
        stream = self.tor_stream if source == 'tor' else self.dns_stream
        stream.append(message, level, timestamp)
