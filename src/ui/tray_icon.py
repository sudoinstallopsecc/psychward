from PySide6.QtWidgets import QSystemTrayIcon, QMenu
from PySide6.QtGui import QAction
from PySide6.QtCore import QCoreApplication, Signal

from src.ui.icon import app_icon


class TrayIcon(QSystemTrayIcon):
    status_refreshed = Signal(dict)

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.setIcon(app_icon())
        self.setToolTip('Psych Ward')
        self.status_refreshed.connect(self.update_status)

        menu = QMenu()
        self.action_status = QAction('Stopped')
        self.action_status.setEnabled(False)
        menu.addAction(self.action_status)
        menu.addSeparator()

        self.action_toggle = QAction('Start')
        self.action_toggle.triggered.connect(self._toggle)
        menu.addAction(self.action_toggle)

        self.action_newid = QAction('New Identity')
        self.action_newid.triggered.connect(self._newid)
        menu.addAction(self.action_newid)

        menu.addSeparator()

        self.action_show = QAction('Show Window')
        self.action_show.triggered.connect(parent.show)
        menu.addAction(self.action_show)

        self.action_quit = QAction('Quit')
        self.action_quit.triggered.connect(QCoreApplication.quit)
        menu.addAction(self.action_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activate)

    def _toggle(self):
        status = self.controller.get_status()
        if status['tor']['status'] == 'running':
            self.controller.stop_async(callback=lambda error: self.status_refreshed.emit(self.controller.get_status()))
        else:
            self.controller.start_async(callback=lambda result: self.status_refreshed.emit(self.controller.get_status()))

    def _newid(self):
        self.controller.new_identity_async(callback=lambda error: self.status_refreshed.emit(self.controller.get_status()))

    def _on_activate(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            parent = self.parent()
            parent.show()
            parent.raise_()
            parent.activateWindow()

    def update_status(self, status: dict):
        tor = status.get('tor', {})
        running = tor.get('status') == 'running'
        ip = tor.get('ip', '—')

        if running:
            self.setToolTip(f'Psych Ward\nTor: {ip}')
            self.action_status.setText(f'Connected — {ip}')
            self.action_toggle.setText('Stop')
        else:
            self.setToolTip('Psych Ward — Stopped')
            self.action_status.setText('Disconnected')
            self.action_toggle.setText('Start')
