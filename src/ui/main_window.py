import threading

from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, QTimer, Signal

from src.ui.styles import apply_theme, BG_DARK, FONT_HEADER, FONT_UI
from src.ui.components import icon_char
from src.ui.icon import app_icon
from src.ui.dashboard import Dashboard
from src.ui.settings_view import SettingsView
from src.ui.log_viewer import LogViewer
from src.ui.tray_icon import TrayIcon
from src.controller import PsychWardController
from src.utils.activity_log import create_activity_logger
from src.utils.settings import AUTOSTART_DEFAULT, get_bool


def _parse_resolver(message: str) -> tuple[str, str] | None:
    """Pull the chosen resolver and its latency out of a dnscrypt-proxy line.

    Matches both the startup pick ("Server with the lowest initial latency: X
    (rtt: 229ms)") and later rotations ("Server firing: X").
    """
    marker = 'lowest initial latency:'
    if marker in message:
        tail = message.split(marker, 1)[1].strip()
        if '(rtt:' in tail:
            name, rtt = tail.split('(rtt:', 1)
            return name.strip(), rtt.strip().rstrip(')')
        return tail, ''
    if message.startswith('Server firing:'):
        return message.split(':', 1)[1].strip(), ''
    return None


class NavigationButton(QPushButton):
    def __init__(self, label: str, icon_name: str):
        super().__init__(f'  {icon_char(icon_name)}   {label}')
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(46)
        self.setStyleSheet(f'''
            QPushButton {{
                background: transparent; border: 1px solid transparent; border-left: 3px double transparent;
                border-radius: 0; color: #979490; text-align: left; padding: 0 16px;
                font-family: '{FONT_HEADER}', serif; font-size: 12px; font-weight: 600; letter-spacing: 0.16em;
            }}
            QPushButton:hover {{ background: rgba(0, 0, 0, 0.6); }}
            QPushButton:checked {{ background: #040404; border-color: rgba(208,206,202,.16); border-left-color: #cecbc6; color: #e6e4e0; }}
        ''')


class MainWindow(QMainWindow):
    services_started = Signal(dict)
    firewall_completed = Signal(dict, bool)
    stop_completed = Signal(object)
    newid_completed = Signal(object)
    network_event = Signal(dict)

    def __init__(self, controller: PsychWardController):
        super().__init__()
        self.controller = controller
        self.activity_logger = create_activity_logger()
        self.setWindowTitle('Psych Ward')
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1100, 700)
        self.resize(1420, 880)
        self.setStyleSheet(f'QMainWindow {{ background-color: {BG_DARK}; }}')
        self.setup_ui()
        self.setup_tray()
        apply_theme(QApplication.instance())
        self.services_started.connect(self._finish_start)
        self.firewall_completed.connect(self._finish_firewall)
        self.stop_completed.connect(self._finish_stop)
        self.newid_completed.connect(self._finish_newid)
        # Events arrive on the helper's reader thread; the signal hops them onto
        # the GUI thread before anything touches a widget.
        self.network_event.connect(self._on_network_event)
        self.controller.services.subscribe(self.network_event.emit)

        self._refreshing_info = False
        self._info_timer = QTimer(self)
        self._info_timer.setInterval(3000)
        self._info_timer.timeout.connect(self._on_info_tick)
        self._info_timer.start()
        self._rotate_timer = QTimer(self)
        self._rotate_timer.setInterval(60 * 60 * 1000)
        self._rotate_timer.timeout.connect(self._on_rotate_tick)
        self._rotate_timer.start()

        # Connecting is an explicit user action: the app never reaches the Tor
        # network on its own unless the user opted in via Settings.
        if get_bool('autostart', AUTOSTART_DEFAULT):
            self._on_toggle_connect(force_start=True)
        else:
            self._refresh_all()

    def setup_ui(self):
        shell = QWidget()
        shell.setStyleSheet('background: #070707;')
        root = QHBoxLayout(shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setFixedWidth(238)
        sidebar.setStyleSheet('background: #090909; border-right: 1px solid rgba(208,206,202,.14);')
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 26, 20, 22)
        sidebar_layout.setSpacing(6)

        brand = QLabel('PSYCH WARD')
        brand.setStyleSheet(
            f"font-family: '{FONT_UI}', 'DejaVu Sans', sans-serif; font-size: 19px; font-weight: 700;"
            f" letter-spacing: 0.16em; color: #f0efec; background: transparent;"
        )
        sidebar_layout.addWidget(brand)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet('background: rgba(208,206,202,.28); border: none;')
        sidebar_layout.addWidget(rule)
        sidebar_layout.addSpacing(16)

        self.dashboard = Dashboard(self.controller)
        self.settings_view = SettingsView()
        self.log_viewer = LogViewer()
        self.pages = QStackedWidget()
        for page in (self.dashboard, self.settings_view, self.log_viewer):
            self.pages.addWidget(page)

        nav_entries = (
            ('Dashboard', 'home'),
            ('Settings', 'settings'), ('Logs', 'description'),
        )
        self.nav_buttons = []
        for index, (label, icon) in enumerate(nav_entries):
            button = NavigationButton(label, icon)
            button.clicked.connect(lambda checked, page=index: self._select_page(page))
            sidebar_layout.addWidget(button)
            self.nav_buttons.append(button)
        sidebar_layout.addStretch()

        footer = QLabel('#failedtherapy')
        footer.setStyleSheet('color: #6f6c68; font-size: 17px; background: transparent;')
        sidebar_layout.addWidget(footer)

        root.addWidget(sidebar)
        root.addWidget(self.pages, 1)
        self.setCentralWidget(shell)
        self._select_page(0)

        self.dashboard.toggle_connect.connect(self._on_toggle_connect)
        self.dashboard.newid_requested.connect(self._on_newid)
        self.dashboard.firewall_enable.connect(self._on_firewall)

    def _select_page(self, index: int):
        self.pages.setCurrentIndex(index)
        for button_index, button in enumerate(self.nav_buttons):
            button.setChecked(button_index == index)
        widget = self.pages.widget(index)
        if hasattr(widget, 'on_page_shown'):
            widget.on_page_shown()

    def setup_tray(self):
        self.tray = TrayIcon(self, self.controller)
        self.tray.show()

    def log(self, msg: str, level: str = 'info'):
        self.log_viewer.append(msg, level)
        self.activity_logger.info(msg)

    def _set_busy(self, busy: bool):
        self.dashboard.set_controls_enabled(not busy)

    def _on_toggle_connect(self, force_start: bool = False):
        if self.controller.tor.is_running and not force_start:
            self._on_stop()
        else:
            self._on_start()

    def _on_start(self):
        self._set_busy(True)
        self.log('Starting Psych Ward...')
        self.controller.start_async(callback=lambda results: self.services_started.emit(results))

    def _finish_start(self, results: dict):
        for service, state in results.items():
            self.log(f'  {service}: {state}', 'ok' if state == 'ok' else 'err')
        firewall_state = results.get('firewall', '')
        if firewall_state.startswith('error'):
            self.dashboard.show_warning(f'Kill switch did not arm: {firewall_state[len("error: "):]}')
        self._set_busy(False)
        self._refresh_all()

    def _on_stop(self):
        self._set_busy(True)
        self.log('Stopping Psych Ward...', 'warn')
        self.controller.stop_async(callback=lambda error: self.stop_completed.emit(error))

    def _finish_stop(self, error):
        self.log(f'  Stop failed: {error}', 'err') if error else self.log('  Stopped', 'warn')
        self._set_busy(False)
        self._refresh_all()

    def _on_newid(self):
        self._set_busy(True)
        self.log('Requesting new identity...')
        self.controller.new_identity_async(callback=lambda error: self.newid_completed.emit(error))

    def _finish_newid(self, error):
        self.log(f'  New identity failed: {error}', 'err') if error else self.log('  New identity active', 'ok')
        self._set_busy(False)
        self._refresh_all()

    def _on_firewall(self, enable: bool):
        self.log('Enabling kill switch...' if enable else 'Disabling kill switch...', 'info' if enable else 'warn')

        def _run():
            result = self.controller.apply_firewall() if enable else self.controller.remove_firewall()
            self.firewall_completed.emit(result, enable)

        threading.Thread(target=_run, daemon=True).start()

    def _finish_firewall(self, result: dict, enabled: bool):
        if result['success']:
            self.log(f'  Kill switch {"enabled" if enabled else "disabled"}', 'ok')
        else:
            self.log(f'  Kill switch failed: {result["output"]}', 'err')
        self._refresh_all()

    def _on_network_event(self, event: dict):
        source = event.get('source', 'tor')
        level = event.get('level', 'notice')
        message = event.get('message', '')
        kind = event.get('kind')
        # Bootstrap events only drive the progress text: Tor already logs the
        # same milestones in its own words, so printing both duplicates them.
        if not event.get('silent'):
            self.log_viewer.append_network(source, level, message, event.get('ts', ''))

        if kind == 'bootstrap':
            progress = event.get('progress')
            self.dashboard.set_bootstrap(progress, event.get('summary', ''))
        # Only the daemons' own warnings reach the banner. Circuit churn is
        # normal traffic, not something the user needs alerting about.
        if level in ('warn', 'err') and kind != 'circuit':
            self.dashboard.show_warning(f'{source.upper()}: {message}')
        if source == 'dnscrypt':
            resolver = _parse_resolver(message)
            if resolver:
                self.dashboard.set_resolver(*resolver)

    def _on_rotate_tick(self):
        if get_bool('rotate_hourly', False) and self.controller.tor.is_running:
            self._on_newid()

    def _on_info_tick(self):
        if self._refreshing_info or not self.controller.tor.is_running:
            return
        self._refreshing_info = True

        def _run():
            try:
                self.controller.tor.refresh_info()
            except Exception:
                pass
            finally:
                self._refreshing_info = False

        threading.Thread(target=_run, daemon=True).start()

    def _refresh_all(self):
        status = self.controller.get_status()
        self.dashboard.update_status(status)
        self.tray.update_status(status)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        if get_bool('tray_notifications', True):
            self.tray.showMessage(
                'Psych Ward',
                'Application minimized to tray',
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
