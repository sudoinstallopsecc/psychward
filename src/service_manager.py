import subprocess
from pathlib import Path

from src.control_bridge import ControlBridge


SERVICE_SCRIPT_PATH = Path(__file__).parent.parent / 'scripts' / 'psych-ward-service.sh'
TOR_UNIT = 'psych-ward-tor.service'
DNSCRYPT_UNIT = 'psych-ward-dnscrypt.service'


class PrivacyServiceManager:
    """Talks to the privileged helper, which is started once per session.

    Every privileged action goes through the same long-lived process, so the
    user authenticates once instead of on every status refresh.
    """

    def __init__(self):
        self.bridge = ControlBridge()

    def subscribe(self, callback) -> None:
        self.bridge.event_callbacks.append(callback)

    def shutdown(self) -> None:
        self.bridge.stop()

    def start_all(self) -> dict:
        return self._command('start-all')

    def stop_all(self) -> dict:
        return self._command('stop-all')

    def request_new_identity(self) -> dict:
        return self._command('newid')

    def tor_info(self) -> dict:
        reply = self._command('info')
        data = reply['output'] if reply['success'] else None
        if isinstance(data, dict):
            return data
        return {'status': 'running', 'circuits': [], 'error': reply['output']}

    def tor_streams(self) -> list:
        reply = self._command('streams')
        return reply['output'] if reply['success'] and isinstance(reply['output'], list) else []

    def is_tor_running(self) -> bool:
        return self._is_running(TOR_UNIT)

    def is_dnscrypt_running(self) -> bool:
        return self._is_running(DNSCRYPT_UNIT)

    @staticmethod
    def _is_running(unit: str) -> bool:
        try:
            result = subprocess.run(
                ['systemctl', 'is-active', '--quiet', unit],
                capture_output=True, text=True, timeout=5,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def _command(self, command: str) -> dict:
        started, error = self.bridge.ensure_started()
        if not started:
            return {'success': False, 'output': error}
        reply = self.bridge.request(command)
        if reply is None:
            return {'success': False, 'output': 'The privileged helper stopped responding'}
        return {'success': bool(reply.get('ok')), 'output': reply.get('data')}
