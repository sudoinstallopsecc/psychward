from datetime import datetime

from src.service_manager import PrivacyServiceManager


def pick_primary_circuit(circuits: list) -> dict | None:
    """Pick the circuit that actually carries user traffic.

    Tor also builds short internal circuits (e.g. single-hop ONEHOP_TUNNEL
    circuits for its own directory fetches) that show up as BUILT too; those
    aren't the 3-hop route a user's traffic goes through, so they're skipped
    in favor of a real multi-hop, non-internal circuit when one exists.
    """
    candidates = [c for c in circuits if c.get('status') == 'BUILT' and c.get('path')]
    preferred = [
        c for c in candidates
        if len(c['path']) >= 3 and 'IS_INTERNAL' not in (c.get('build_flags') or [])
    ]
    for group in (preferred, candidates):
        if group:
            return group[0]
    return None


class TorManager:
    def __init__(self, services: PrivacyServiceManager):
        self.services = services
        self._info: dict = {'circuits': []}
        self._identity_since: datetime | None = None

    @property
    def is_running(self) -> bool:
        return self.services.is_tor_running()

    def start(self) -> None:
        result = self.services.start_all()
        if not result['success']:
            raise RuntimeError(result['output'])
        self.refresh_info()

    def stop(self) -> None:
        result = self.services.stop_all()
        if not result['success']:
            raise RuntimeError(result['output'])
        self._info = {'circuits': []}
        self._identity_since = None

    def restart(self) -> None:
        self.stop()
        self.start()

    def get_info(self) -> dict:
        if not self.is_running:
            return {'status': 'stopped', 'ip': None, 'country': None, 'circuits': 0}

        return {
            'status': 'running',
            'ip': self._info.get('ip'),
            'fingerprint': self._info.get('fingerprint', ''),
            'circuits': len(self._info.get('circuits', [])),
            'traffic_read': self._info.get('traffic_read', 0),
            'traffic_written': self._info.get('traffic_written', 0),
            'identity_since': self._identity_since,
            'exit_ip': self._info.get('exit_ip'),
            'exit_country': self._info.get('exit_country'),
        }

    def get_hop_addresses(self) -> list[str | None]:
        return self._info.get('hop_addresses', [])

    def get_new_identity(self) -> None:
        if not self.is_running:
            raise RuntimeError('Tor is not running')
        result = self.services.request_new_identity()
        if not result['success']:
            raise RuntimeError(result['output'])
        self.refresh_info()
        self._identity_since = datetime.now()

    def refresh_info(self) -> None:
        if self.is_running:
            self._info = self.services.tor_info()
            if self._identity_since is None:
                self._identity_since = datetime.now()

    def get_circuits(self) -> list[dict]:
        return self._info.get('circuits', [])

    def get_exit_relay(self) -> tuple[str, str] | None:
        circuit = pick_primary_circuit(self._info.get('circuits', []))
        if not circuit:
            return None
        hop = circuit['path'][-1]
        fingerprint = hop[0]
        nickname = hop[1] if len(hop) > 1 else fingerprint
        return fingerprint, nickname
