import pwd
import subprocess
from pathlib import Path


SCRIPT_PATH = Path(__file__).parent.parent / 'scripts' / 'psych-ward-firewall.sh'
STATE_PATH = Path('/run/psych-ward-firewall/firewall-state')


class FirewallManager:
    def __init__(self):
        self._active = STATE_PATH.is_file()

    def apply(self) -> dict:
        try:
            tor_uid = pwd.getpwnam('psychward').pw_uid
        except KeyError:
            return {'success': False, 'output': 'The psychward service user is not installed.'}
        cmd = [
            'pkexec', str(SCRIPT_PATH), 'apply',
            '--tor-uid', str(tor_uid),
            '--trans-port', '19040',
            '--dns-port', '53535',
            '--sniffer-port', '15353',
        ]
        return self._run(cmd)

    def remove(self) -> dict:
        return self._run(['pkexec', str(SCRIPT_PATH), 'remove'])

    def status(self) -> dict:
        self._active = STATE_PATH.is_file()
        return {'active': self._active, 'kill_switch': self._active}

    def _run(self, cmd: list[str]) -> dict:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            out = r.stdout.strip()
            err = r.stderr.strip()
            success = r.returncode == 0

            if success:
                text = out
                self._active = STATE_PATH.is_file()
            else:
                text = err or out or 'Unknown error'

            return {'success': success, 'output': text}

        except FileNotFoundError:
            return {'success': False, 'output': 'pkexec not found. Install policykit-1.'}
        except subprocess.TimeoutExpired:
            return {'success': False, 'output': 'Command timed out'}
        except Exception as e:
            return {'success': False, 'output': str(e)}
