import hashlib
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.ui.components import IconLabel, Panel, PrimaryButton, StatusDot, force_plain_text, page_title, table_widget
from src.ui.styles import (
    ACCENT, ERROR, ERROR_BG, ERROR_BORDER, FONT_HEADER, FONT_MONO, SUCCESS,
    TEXT_LABEL, TEXT_PRIMARY, TEXT_SECONDARY, TEXT_TERTIARY,
)
from src.tor_manager import pick_primary_circuit


ROLES = ['Entry', 'Middle', 'Exit']


def circuit_fingerprint(circuits: list) -> str:
    built = pick_primary_circuit(circuits)
    if not built:
        return '—'
    joined = '|'.join(hop[0] for hop in built['path'])
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


class Dashboard(QWidget):
    """Single page covering the whole privacy path: connect, route, identity and DNS."""

    toggle_connect = Signal()
    newid_requested = Signal()
    firewall_enable = Signal(bool)

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._bootstrap_text = ''
        self._firewall_ok = False
        self._build()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(3000)

    def _build(self):
        self.setStyleSheet('Dashboard { background: #070707; }')
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        page = QVBoxLayout(body)
        page.setContentsMargins(28, 24, 28, 28)
        page.setSpacing(18)

        header = QHBoxLayout()
        header.addWidget(page_title('DASHBOARD'))
        header.addStretch()
        self.system_dot = StatusDot()
        self.system_state = QLabel('Services offline')
        self.system_state.setStyleSheet(f'color: {TEXT_SECONDARY}; font-size: 11.5px; background: transparent;')
        header.addWidget(self.system_dot)
        header.addSpacing(6)
        header.addWidget(self.system_state)
        page.addLayout(header)

        status = Panel('Connection', 'Tor and the encrypted resolver')
        state_row = QHBoxLayout()
        state_row.setSpacing(16)
        self.status_word = QLabel('DISCONNECTED')
        self.status_word.setStyleSheet(
            f"font-family: '{FONT_HEADER}', serif; font-size: 30px; font-weight: 700;"
            f" letter-spacing: 0.1em; color: {TEXT_TERTIARY}; background: transparent;"
        )
        state_row.addWidget(self.status_word)
        state_row.addStretch()
        self.btn_connect = PrimaryButton('CONNECT', filled=True)
        self.btn_connect.setFixedWidth(220)
        self.btn_connect.clicked.connect(self.toggle_connect.emit)
        state_row.addWidget(self.btn_connect)
        status.content.addLayout(state_row)

        self.status_line = QLabel('Connect to route your traffic through Tor.')
        self.status_line.setStyleSheet(f'color: {TEXT_SECONDARY}; font-size: 12.5px; background: transparent;')
        status.content.addWidget(self.status_line)

        self.warning_label = QLabel('')
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(False)
        self.warning_label.setStyleSheet(
            f'color: {ERROR}; font-size: 12px; background: {ERROR_BG};'
            f' border: 1px solid {ERROR_BORDER}; border-radius: 2px; padding: 8px 12px;'
        )
        status.content.addWidget(self.warning_label)
        page.addWidget(status)

        top = QGridLayout()
        top.setSpacing(18)
        top.setColumnStretch(0, 1)
        top.setColumnStretch(1, 1)

        route = Panel('Route', 'The three relays your traffic passes through')
        self.hop_rows = []
        for role in ROLES:
            row = QHBoxLayout()
            row.setSpacing(14)
            code = QLabel('——')
            code.setFixedWidth(64)
            code.setStyleSheet(
                f"font-family: '{FONT_MONO}', monospace; font-size: 11px; padding: 5px 6px;"
                f" background: #040404; color: {ACCENT};"
            )
            row.addWidget(code)
            col = QVBoxLayout()
            col.setSpacing(2)
            name = QLabel('—')
            name.setStyleSheet(f"font-family: '{FONT_MONO}', monospace; font-size: 14px; color: {TEXT_PRIMARY}; background: transparent;")
            sub = QLabel(role)
            sub.setStyleSheet(f'color: {TEXT_TERTIARY}; font-size: 11.5px; background: transparent;')
            col.addWidget(name)
            col.addWidget(sub)
            row.addLayout(col, 1)
            route.content.addLayout(row)
            self.hop_rows.append((code, name, sub))
        top.addWidget(route, 0, 0)

        identity = Panel('Identity', 'What the far end of the circuit sees')
        self.identity_rows = {}
        for key, label in (
            ('fingerprint', 'CIRCUIT FINGERPRINT'), ('exit_ip', 'EXIT IP'),
            ('exit_country', 'EXIT COUNTRY'), ('since', 'IDENTITY SINCE'),
        ):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setStyleSheet(
                f"font-family: '{FONT_HEADER}', serif; font-size: 10px; letter-spacing: 0.18em;"
                f" color: {TEXT_LABEL}; background: transparent;"
            )
            row.addWidget(name)
            row.addStretch()
            value = QLabel('—')
            value.setStyleSheet(f"font-family: '{FONT_MONO}', monospace; font-size: 13px; color: {TEXT_PRIMARY}; background: transparent;")
            row.addWidget(value)
            identity.content.addLayout(row)
            self.identity_rows[key] = value

        resolver_row = QHBoxLayout()
        resolver_name = QLabel('DNS RESOLVER')
        resolver_name.setStyleSheet(
            f"font-family: '{FONT_HEADER}', serif; font-size: 10px; letter-spacing: 0.18em;"
            f" color: {TEXT_LABEL}; background: transparent;"
        )
        resolver_row.addWidget(resolver_name)
        resolver_row.addStretch()
        self.resolver_value = QLabel('—')
        self.resolver_value.setStyleSheet(
            f"font-family: '{FONT_MONO}', monospace; font-size: 13px; color: {TEXT_PRIMARY}; background: transparent;"
        )
        resolver_row.addWidget(self.resolver_value)
        identity.content.addLayout(resolver_row)

        identity.content.addSpacing(6)
        self.protection_rows = {}
        for key, label in (
            ('dns', 'DNS encrypted (DNSCrypt)'),
            ('killswitch', 'Kill switch active'),
        ):
            row = QHBoxLayout()
            row.setSpacing(10)
            icon = IconLabel('shield_lock', 17, TEXT_TERTIARY)
            row.addWidget(icon)
            text = QLabel(label)
            text.setStyleSheet('color: #dbd9d5; font-size: 12px; background: transparent;')
            row.addWidget(text, 1)
            state = QLabel('OFF')
            state.setStyleSheet(f'color: {TEXT_TERTIARY}; font-size: 11px; letter-spacing: 0.1em; background: transparent;')
            row.addWidget(state)
            identity.content.addLayout(row)
            self.protection_rows[key] = (icon, state)
        top.addWidget(identity, 0, 1)
        page.addLayout(top)

        health = Panel('Health', 'Live counters from the local Tor daemon')
        health_row = QHBoxLayout()
        health_row.setSpacing(36)
        self.health_values = {}
        for key, label in (
            ('circuits', 'BUILT CIRCUITS'), ('down', 'DOWNLOADED'),
            ('up', 'UPLOADED'), ('age', 'CIRCUIT AGE'),
        ):
            col = QVBoxLayout()
            col.setSpacing(4)
            name = QLabel(label)
            name.setStyleSheet(
                f"font-family: '{FONT_HEADER}', serif; font-size: 10px; letter-spacing: 0.18em;"
                f" color: {TEXT_LABEL}; background: transparent;"
            )
            value = QLabel('—')
            value.setStyleSheet(f"font-family: '{FONT_MONO}', monospace; font-size: 16px; color: {TEXT_PRIMARY}; background: transparent;")
            col.addWidget(name)
            col.addWidget(value)
            health_row.addLayout(col)
            self.health_values[key] = value
        health_row.addStretch()
        health.content.addLayout(health_row)
        page.addWidget(health)

        actions = Panel('Quick actions')
        actions_row = QHBoxLayout()
        actions_row.setSpacing(14)
        self.btn_newid = self._action_button('theater_comedy', 'NEW IDENTITY', 'Rebuild the circuit')
        self.btn_clear_dns = self._action_button('dns', 'CLEAR DNS LOG', 'Forget recent lookups')
        self.btn_killswitch = self._action_button('gpp_maybe', 'KILL SWITCH · OFF', 'Blocks leaks if the circuit drops')
        actions_row.addWidget(self.btn_newid)
        actions_row.addWidget(self.btn_clear_dns)
        actions_row.addWidget(self.btn_killswitch)
        actions_row.addStretch()
        actions.content.addLayout(actions_row)
        page.addWidget(actions)

        self.btn_newid.clicked.connect(self.newid_requested.emit)
        self.btn_clear_dns.clicked.connect(self.controller.dns_sniffer.clear)
        self.btn_killswitch.clicked.connect(self._on_killswitch_clicked)

        dns = Panel('DNS queries', 'Domains resolved locally through the encrypted resolver')
        dns_bar = QHBoxLayout()
        self.dns_count = QLabel('0 queries')
        self.dns_count.setStyleSheet(f'color: {TEXT_TERTIARY}; font-size: 11.5px; background: transparent;')
        dns_bar.addWidget(self.dns_count)
        dns_bar.addStretch()
        self.dns_filter = QLineEdit()
        self.dns_filter.setPlaceholderText('Filter domains…')
        self.dns_filter.setFixedWidth(220)
        self.dns_filter.textChanged.connect(self._render_dns)
        dns_bar.addWidget(self.dns_filter)
        btn_clear = QPushButton('CLEAR')
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.clicked.connect(self._clear_dns)
        dns_bar.addWidget(btn_clear)
        dns.content.addLayout(dns_bar)
        self.dns_table = table_widget(['TIME', 'DOMAIN', 'TYPE'], stretch_column=1)
        self.dns_table.setMinimumHeight(420)
        dns.content.addWidget(self.dns_table)
        page.addWidget(dns, 1)

        page.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll)
        force_plain_text(self)

    def _on_killswitch_clicked(self):
        self.firewall_enable.emit(not self._firewall_ok)

    def _action_button(self, icon: str, label: str, hint: str) -> QPushButton:
        button = QPushButton()
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(230, 92)
        layout = QVBoxLayout(button)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(5)
        icon_label = IconLabel(icon, 22)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label)
        text = QLabel(label)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text.setStyleSheet(
            f"font-family: '{FONT_HEADER}', serif; font-size: 11px; font-weight: 700;"
            f" letter-spacing: 0.14em; color: #dbd9d5; background: transparent;"
        )
        layout.addWidget(text)
        hint_label = QLabel(hint)
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setStyleSheet(f'color: {TEXT_TERTIARY}; font-size: 10.5px; background: transparent;')
        layout.addWidget(hint_label)
        button.setStyleSheet(
            'QPushButton { background: rgba(208,206,202,.028); border: 1px solid rgba(208,206,202,.12);'
            ' border-radius: 2px; } QPushButton:hover { background: #040404; }'
        )
        button.icon_label = icon_label
        button.text_label = text
        button.hint_label = hint_label
        return button

    def on_page_shown(self):
        try:
            self.update_status(self.controller.get_status())
        except Exception:
            pass

    def set_bootstrap(self, progress, summary: str = ''):
        """Show Tor's own bootstrap progress instead of a silent wait."""
        if progress is None:
            return
        if progress >= 100:
            self._bootstrap_text = ''
            return
        self._bootstrap_text = f'Bootstrapping {progress}% — {summary}' if summary else f'Bootstrapping {progress}%'
        if self.status_word.text() != 'CONNECTED':
            self.status_line.setText(self._bootstrap_text)

    def set_resolver(self, name: str, rtt: str):
        self.resolver_value.setText(f'{name} · {rtt}' if rtt else name)

    def show_warning(self, message: str):
        self.warning_label.setText(message)
        self.warning_label.setVisible(True)

    def set_controls_enabled(self, enabled: bool):
        self.btn_connect.setEnabled(enabled)
        self.btn_newid.setEnabled(enabled)

    def update_status(self, status: dict):
        tor = status.get('tor', {})
        dnscrypt = status.get('dnscrypt', {})
        firewall = status.get('firewall', {})
        tor_ok = tor.get('status') == 'running'
        dns_ok = dnscrypt.get('status') == 'running'
        firewall_ok = firewall.get('active', False)
        protected = tor_ok and dns_ok and firewall_ok

        self.status_word.setText('CONNECTED' if tor_ok else 'DISCONNECTED')
        self.status_word.setStyleSheet(
            f"font-family: '{FONT_HEADER}', serif; font-size: 30px; font-weight: 700;"
            f" letter-spacing: 0.1em; color: {ACCENT if tor_ok else TEXT_TERTIARY}; background: transparent;"
        )
        if protected:
            self._bootstrap_text = ''
            self.status_line.setText('Your traffic is routed through three relays.')
            self.warning_label.setVisible(False)
        elif tor_ok:
            self.status_line.setText('Tor is running, but the kill switch is not active — traffic may not be protected.')
        else:
            self.status_line.setText(self._bootstrap_text or 'Connect to route your traffic through Tor.')
        self.btn_connect.setText('DISCONNECT' if tor_ok else 'CONNECT')
        self.btn_newid.setEnabled(tor_ok)

        circuits = self.controller.tor.get_circuits()
        chosen = pick_primary_circuit(circuits)
        addresses = self.controller.tor.get_hop_addresses()
        for i, (code, name, sub) in enumerate(self.hop_rows):
            if chosen and i < len(chosen['path']):
                fingerprint = chosen['path'][i][0]
                nickname = chosen['path'][i][1] if len(chosen['path'][i]) > 1 else ''
                code.setText(fingerprint[:6])
                name.setText(nickname or fingerprint[:12])
                address = addresses[i] if i < len(addresses) and addresses[i] else 'address unavailable'
                sub.setText(f'{ROLES[i]} · {address}')
            else:
                code.setText('——')
                name.setText('—')
                sub.setText(ROLES[i])

        self.identity_rows['fingerprint'].setText(circuit_fingerprint(circuits))
        self.identity_rows['exit_ip'].setText(tor.get('exit_ip') or '—')
        self.identity_rows['exit_country'].setText((tor.get('exit_country') or '—').upper())
        since = tor.get('identity_since')
        self.identity_rows['since'].setText(since.strftime('%H:%M:%S') if since else '—')

        for key, on in (('dns', dns_ok), ('killswitch', firewall_ok)):
            icon, state = self.protection_rows[key]
            icon.set_color(SUCCESS if on else TEXT_TERTIARY, 17)
            state.setText('ON' if on else 'OFF')
            state.setStyleSheet(
                f'color: {SUCCESS if on else TEXT_TERTIARY}; font-size: 11px;'
                f' letter-spacing: 0.1em; background: transparent;'
            )

        self.health_values['circuits'].setText(str(tor.get('circuits', 0)))
        self.health_values['down'].setText(_format_bytes(tor.get('traffic_read', 0)))
        self.health_values['up'].setText(_format_bytes(tor.get('traffic_written', 0)))
        if since:
            secs = int((datetime.now() - since).total_seconds())
            self.health_values['age'].setText(f'{secs // 60}m {secs % 60}s')
        else:
            self.health_values['age'].setText('—')

        self._firewall_ok = firewall_ok
        self.btn_killswitch.text_label.setText(f'KILL SWITCH · {"ARMED" if firewall_ok else "OFF"}')
        self.btn_killswitch.text_label.setStyleSheet(
            f"font-family: '{FONT_HEADER}', serif; font-size: 11px; font-weight: 700;"
            f" letter-spacing: 0.14em; color: {SUCCESS if firewall_ok else '#dbd9d5'}; background: transparent;"
        )
        self.btn_killswitch.hint_label.setText(
            'Traffic is cut if the circuit drops.' if firewall_ok
            else 'Traffic keeps flowing unprotected if the circuit drops.'
        )
        self.btn_killswitch.icon_label.set_color(SUCCESS if firewall_ok else TEXT_SECONDARY, 22)

        self.system_dot.set_status(protected, SUCCESS if protected else TEXT_TERTIARY)
        self.system_state.setText(
            'Privacy path protected' if protected
            else ('Protection incomplete' if tor_ok else 'Services offline')
        )

        self._render_dns()

    def _clear_dns(self):
        self.controller.dns_sniffer.clear()
        self._render_dns()

    def _render_dns(self):
        records = self.controller.dns_sniffer.records
        query = self.dns_filter.text().strip().lower()
        if query:
            records = [r for r in records if query in r.domain.lower()]
        self.dns_count.setText(f'{len(records)} queries')
        rows = list(reversed(records))[:200]
        self.dns_table.setRowCount(len(rows))
        for i, record in enumerate(rows):
            self.dns_table.setItem(i, 0, QTableWidgetItem(record.timestamp.strftime('%H:%M:%S')))
            self.dns_table.setItem(i, 1, QTableWidgetItem(record.domain))
            self.dns_table.setItem(i, 2, QTableWidgetItem(record.qtype))

    def _poll(self):
        try:
            self.update_status(self.controller.get_status())
        except Exception:
            pass


def _format_bytes(value: int) -> str:
    value = value or 0
    if value >= 1024 * 1024:
        return f'{value / 1024 / 1024:.1f} MB'
    return f'{value / 1024:.0f} KB'
