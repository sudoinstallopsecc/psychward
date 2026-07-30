"""Long-lived privileged helper.

The GUI used to spawn `pkexec` + Python + stem for every status refresh, which
cost about four seconds per cycle and opened a fresh Tor control connection each
time. This helper is launched once instead: it keeps a single control connection
open, streams Tor events as they happen, tails the DNSCrypt journal, and answers
commands over stdin. One authentication per session, real-time data.

Protocol (newline-delimited JSON, both directions):
  in   {"id": 1, "command": "info"}
  out  {"type": "reply", "id": 1, "ok": true, "data": {...}}
  out  {"type": "event", "source": "tor", "level": "notice", "message": "..."}
"""

import json
import subprocess
import sys
import threading
import time

from stem.control import Controller, EventType

from src.tor_manager import pick_primary_circuit


CONTROL_PORT = 19051
TOR_UNIT = 'psych-ward-tor.service'
DNSCRYPT_UNIT = 'psych-ward-dnscrypt.service'
MAX_COMMAND_BYTES = 4096
# Absolute paths: this process is root, so never resolve helpers through PATH.
SYSTEMCTL = '/usr/bin/systemctl'
JOURNALCTL = '/usr/bin/journalctl'
ALLOWED_COMMANDS = frozenset({'ping', 'start-all', 'stop-all', 'info', 'newid', 'streams', 'quit'})

_write_lock = threading.Lock()


def _emit(payload: dict) -> None:
    with _write_lock:
        try:
            sys.stdout.write(json.dumps(payload) + '\n')
            sys.stdout.flush()
        except (BrokenPipeError, ValueError):
            pass


def emit_event(source: str, level: str, message: str, **extra) -> None:
    payload = {'type': 'event', 'source': source, 'level': level, 'message': message}
    payload.update(extra)
    _emit(payload)


def _unit_active(unit: str) -> bool:
    try:
        return subprocess.run(
            [SYSTEMCTL, 'is-active', '--quiet', unit], timeout=5
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class TorLink:
    """Owns the single Tor control connection and republishes its events."""

    def __init__(self):
        self._controller: Controller | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._maintain, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        self._close()

    def _close(self) -> None:
        with self._lock:
            controller, self._controller = self._controller, None
        if controller:
            try:
                controller.close()
            except Exception:
                pass

    @property
    def controller(self) -> Controller | None:
        with self._lock:
            return self._controller

    def _maintain(self) -> None:
        while not self._stop.is_set():
            if self.controller is not None:
                if not _unit_active(TOR_UNIT):
                    self._close()
                    emit_event('tor', 'warn', 'Control connection lost — Tor stopped')
                time.sleep(2)
                continue
            # Tor opens its control port immediately but finishes bootstrapping
            # a couple of seconds later, so poll tightly: a slow retry here
            # means subscribing after the bootstrap events have already fired.
            if _unit_active(TOR_UNIT):
                self._connect()
            time.sleep(0.2)

    def _connect(self) -> None:
        try:
            controller = Controller.from_port(port=CONTROL_PORT)
            controller.authenticate()
        except Exception:
            return
        with self._lock:
            self._controller = controller
        try:
            controller.add_event_listener(self._on_log, EventType.NOTICE, EventType.WARN, EventType.ERR)
            controller.add_event_listener(self._on_status, EventType.STATUS_CLIENT)
            controller.add_event_listener(self._on_circuit, EventType.CIRC)
        except Exception as error:
            emit_event('tor', 'warn', f'Could not subscribe to Tor events: {error}')
        emit_event('tor', 'notice', 'Control connection established')
        self._emit_current_bootstrap(controller)

    @staticmethod
    def _emit_current_bootstrap(controller: Controller) -> None:
        """Publish where bootstrap already is, in case we subscribed mid-flight."""
        try:
            phase = controller.get_info('status/bootstrap-phase', '')
        except Exception:
            return
        if 'PROGRESS=' not in phase:
            return
        try:
            progress = int(phase.split('PROGRESS=', 1)[1].split()[0])
        except (IndexError, ValueError):
            return
        summary = ''
        if 'SUMMARY=' in phase:
            summary = phase.split('SUMMARY=', 1)[1].strip().strip('"')
        emit_event(
            'tor', 'notice',
            f'Bootstrapped {progress}% — {summary}' if summary else f'Bootstrapped {progress}%',
            kind='bootstrap', progress=progress, summary=summary, silent=True,
        )

    def _on_log(self, event) -> None:
        level = getattr(event, 'runlevel', 'NOTICE') or 'NOTICE'
        emit_event('tor', level.lower(), getattr(event, 'message', str(event)))

    def _on_status(self, event) -> None:
        if getattr(event, 'action', '') != 'BOOTSTRAP':
            return
        arguments = getattr(event, 'arguments', {}) or {}
        progress = arguments.get('PROGRESS')
        summary = (arguments.get('SUMMARY') or '').strip('"')
        if progress is None:
            return
        emit_event(
            'tor', 'notice', f'Bootstrapped {progress}% — {summary}' if summary else f'Bootstrapped {progress}%',
            kind='bootstrap', progress=int(progress), summary=summary, silent=True,
        )

    def _on_circuit(self, event) -> None:
        status = getattr(event, 'status', '')
        if status not in ('BUILT', 'CLOSED', 'FAILED'):
            return
        path = getattr(event, 'path', ()) or ()
        names = ' → '.join(hop[1] or hop[0][:8] for hop in path) or '—'
        reason = getattr(event, 'reason', None)
        # Tor's adaptive build timeout marks slow circuits FAILED and then often
        # completes them anyway, so a TIMEOUT here is routine rather than a
        # problem worth alarming the user about.
        routine = status != 'FAILED' or reason in ('TIMEOUT', 'FINISHED', None)
        message = f'Circuit {event.id} {status.lower()}: {names}'
        if reason:
            message += f' ({reason})'
        emit_event('tor', 'notice' if routine else 'warn', message, kind='circuit')


class JournalTail:
    """Follows a unit's journal and republishes it as events."""

    def __init__(self, unit: str, source: str):
        self.unit = unit
        self.source = source
        self._process: subprocess.Popen | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self._process:
            self._process.terminate()

    def _run(self) -> None:
        try:
            self._process = subprocess.Popen(
                [JOURNALCTL, '-u', self.unit, '-f', '-n', '40', '-o', 'short-iso', '--no-pager'],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
            )
        except OSError as error:
            emit_event(self.source, 'warn', f'Cannot read the journal: {error}')
            return
        for line in self._process.stdout:
            if self._stop.is_set():
                break
            line = line.rstrip()
            if not line:
                continue
            # Backlog lines are replayed at startup, so carry the journal's own
            # timestamp instead of stamping everything with the current time.
            timestamp, message = _split_journal_line(line)
            emit_event(self.source, _journal_level(message), _strip_prefix(message), ts=timestamp)


def _split_journal_line(line: str) -> tuple[str, str]:
    parts = line.split(' ', 3)
    if len(parts) < 4 or 'T' not in parts[0]:
        return '', line
    clock = parts[0].split('T', 1)[1][:8]
    return clock, parts[3]


def _journal_level(line: str) -> str:
    upper = line.upper()
    if '[ERROR]' in upper or '[CRITICAL]' in upper or '[FATAL]' in upper:
        return 'err'
    if '[WARN' in upper:
        return 'warn'
    return 'notice'


def _strip_prefix(line: str) -> str:
    # dnscrypt-proxy prefixes every line with "[timestamp] [LEVEL] "; the UI
    # renders its own timestamp and level column, so drop the duplicate.
    if line.startswith('[') and '] [' in line:
        tail = line.split('] ', 2)
        if len(tail) == 3:
            return tail[2]
    return line


def _circuit_payload(controller: Controller) -> list:
    return [
        {
            'id': circuit.id,
            'status': circuit.status,
            'path': [list(hop) for hop in circuit.path],
            'build_flags': list(circuit.build_flags or []),
        }
        for circuit in controller.get_circuits()
    ]


def command_info(controller: Controller) -> dict:
    circuits = _circuit_payload(controller)
    exit_ip, exit_country = None, None
    hop_addresses = []
    built = pick_primary_circuit(circuits)
    if built:
        for hop in built['path']:
            address = None
            try:
                status = controller.get_network_status(hop[0], None)
                if status:
                    address = status.address
            except Exception:
                pass
            hop_addresses.append(address)
        exit_ip = hop_addresses[-1] if hop_addresses else None
        if exit_ip:
            try:
                exit_country = controller.get_info('ip-to-country/%s' % exit_ip, None)
            except Exception:
                pass
    return {
        'status': 'running',
        'ip': controller.get_info('address', None),
        'fingerprint': controller.get_info('fingerprint', ''),
        'circuits': circuits,
        'traffic_read': int(controller.get_info('traffic/read', '0')),
        'traffic_written': int(controller.get_info('traffic/written', '0')),
        'exit_ip': exit_ip,
        'exit_country': exit_country,
        'hop_addresses': hop_addresses,
    }


def handle(command: str, link: TorLink) -> tuple[bool, object]:
    if command == 'start-all':
        result = subprocess.run([SYSTEMCTL, 'start', TOR_UNIT, DNSCRYPT_UNIT], capture_output=True, text=True)
        return result.returncode == 0, (result.stderr or '').strip()
    if command == 'stop-all':
        result = subprocess.run([SYSTEMCTL, 'stop', DNSCRYPT_UNIT, TOR_UNIT], capture_output=True, text=True)
        return result.returncode == 0, (result.stderr or '').strip()
    if command == 'ping':
        return True, 'ok'

    controller = link.controller
    if controller is None:
        return False, 'Tor is not running'
    try:
        if command == 'info':
            return True, command_info(controller)
        if command == 'newid':
            controller.signal('NEWNYM')
            return True, 'ok'
        if command == 'streams':
            return True, [
                {
                    'id': s.id, 'status': s.status, 'circ_id': s.circ_id,
                    'target_address': s.target_address, 'target_port': s.target_port,
                }
                for s in controller.get_streams()
            ]
    except Exception as error:
        return False, str(error)
    return False, f'Unknown command: {command}'


def main() -> None:
    link = TorLink()
    link.start()
    dnscrypt_journal = JournalTail(DNSCRYPT_UNIT, 'dnscrypt')
    dnscrypt_journal.start()
    _emit({'type': 'ready'})

    while True:
        # Bounded read: this process runs as root, so a client that never sends
        # a newline must not be able to grow its memory without limit.
        line = sys.stdin.readline(MAX_COMMAND_BYTES)
        if not line:
            break
        line = line.strip()
        if not line or len(line) >= MAX_COMMAND_BYTES:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(request, dict):
            continue
        command = request.get('command', '')
        # Whitelist: anything not on this list never reaches the handler.
        if command not in ALLOWED_COMMANDS:
            _emit({'type': 'reply', 'id': request.get('id'), 'ok': False, 'data': 'Unsupported command'})
            continue
        if command == 'quit':
            break
        ok, data = handle(command, link)
        _emit({'type': 'reply', 'id': request.get('id'), 'ok': ok, 'data': data})

    dnscrypt_journal.stop()
    link.stop()


if __name__ == '__main__':
    main()
