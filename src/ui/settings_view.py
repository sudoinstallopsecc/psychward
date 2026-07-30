from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.ui.components import Panel, ToggleSwitch
from src.ui.styles import FONT_HEADER, TEXT_PRIMARY, TEXT_TERTIARY
from src.utils.settings import AUTOSTART_DEFAULT, get_bool, set_bool


SETTINGS = [
    ('autostart', 'Connect on launch', 'Off by default: connecting is always your choice', AUTOSTART_DEFAULT),
    ('rotate_hourly', 'Rotate identity hourly', 'Request a fresh circuit automatically every 60 minutes', False),
    ('tray_notifications', 'Tray notifications', 'Show a system notification when minimizing to tray', True),
]


class SettingsView(QWidget):
    setting_changed = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self._build()

    def _build(self):
        self.setStyleSheet('SettingsView { background: #070707; }')
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 20, 24, 20)
        page.setSpacing(14)

        title = QLabel('SETTINGS')
        title.setStyleSheet(f"color: #f0efec; font-family: '{FONT_HEADER}', serif; font-size: 20px; font-weight: 800; background: transparent;")
        page.addWidget(title)

        panel = Panel('Preferences')
        for key, label, hint, default in SETTINGS:
            row = QHBoxLayout()
            text_col = QVBoxLayout()
            name = QLabel(label)
            name.setStyleSheet(f'color: {TEXT_PRIMARY}; font-size: 13px; background: transparent;')
            desc = QLabel(hint)
            desc.setWordWrap(True)
            desc.setStyleSheet(f'color: {TEXT_TERTIARY}; font-size: 11.5px; background: transparent;')
            text_col.addWidget(name)
            text_col.addWidget(desc)
            row.addLayout(text_col, 1)
            toggle = ToggleSwitch(checked=get_bool(key, default))
            toggle.toggled.connect(lambda checked, k=key: self._on_toggle(k, checked))
            row.addWidget(toggle)
            panel.content.addLayout(row)
        page.addWidget(panel)
        page.addStretch()

    def _on_toggle(self, key: str, checked: bool):
        set_bool(key, checked)
        self.setting_changed.emit(key, checked)
