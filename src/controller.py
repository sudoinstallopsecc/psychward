import threading

from src.tor_manager import TorManager
from src.dnscrypt_manager import DNSCryptManager
from src.firewall_manager import FirewallManager
from src.service_manager import PrivacyServiceManager
from src.utils import check_dependencies
from src.utils.dns_sniffer import DnsSniffer
from src.utils.stream_tracker import StreamTracker


class PsychWardController:
    def __init__(self, config_dir: str):
        self.config_dir = config_dir
        self.services = PrivacyServiceManager()
        self.tor = TorManager(self.services)
        self.dnscrypt = DNSCryptManager(self.services)
        self.firewall = FirewallManager()
        self.dns_sniffer = DnsSniffer()
        self.stream_tracker = StreamTracker(self.services, self.dns_sniffer)

    def start_async(self, callback=None):
        def _run():
            result = self.start()
            if callback:
                callback(result)
        threading.Thread(target=_run, daemon=True).start()

    def stop_async(self, callback=None):
        def _run():
            error = None
            try:
                self.stop()
            except Exception as e:
                error = str(e)
            if callback:
                callback(error)
        threading.Thread(target=_run, daemon=True).start()

    def new_identity_async(self, callback=None):
        def _run():
            error = None
            try:
                self.new_identity()
            except Exception as e:
                error = str(e)
            if callback:
                callback(error)
        threading.Thread(target=_run, daemon=True).start()

    def start(self) -> dict[str, str]:
        status = {}
        try:
            result = self.services.start_all()
            if not result['success']:
                raise RuntimeError(result['output'])
            status['tor'] = 'ok' if self.tor.is_running else 'error: service did not start'
            status['dnscrypt'] = 'ok' if self.dnscrypt.is_running else 'error: service did not start'
            self.tor.refresh_info()
        except Exception as e:
            status['tor'] = f'error: {e}'
            status['dnscrypt'] = f'error: {e}'

        if self.tor.is_running and self.dnscrypt.is_running:
            self.dns_sniffer.listen_port = 15353
            self.dns_sniffer.upstream = ('127.0.0.1', 53535)
            try:
                self.dns_sniffer.start()
                status['dns_sniffer'] = 'ok'
            except RuntimeError as error:
                status['dns_sniffer'] = f'error: {error}'

            if self.dns_sniffer.is_running:
                # Connect must mean protected: arm the kill switch (and the NAT
                # redirect it carries) as part of the same action, not a second
                # manual step the user might skip.
                firewall_result = self.apply_firewall()
                status['firewall'] = 'ok' if firewall_result['success'] else f"error: {firewall_result['output']}"

        return status

    def stop(self) -> None:
        self.dns_sniffer.stop()
        self.firewall.remove()
        result = self.services.stop_all()
        if not result['success']:
            raise RuntimeError(result['output'])

    def restart(self) -> dict[str, str]:
        self.stop()
        return self.start()

    def apply_firewall(self) -> dict:
        if not self.tor.is_running or not self.dnscrypt.is_running or not self.dns_sniffer.is_running:
            return {'success': False, 'output': 'Start Tor, DNSCrypt, and the DNS sniffer before enabling the firewall.'}
        return self.firewall.apply()

    def remove_firewall(self) -> dict:
        return self.firewall.remove()

    def get_status(self) -> dict:
        return {
            'tor': self.tor.get_info(),
            'dnscrypt': self.dnscrypt.get_info(),
            'firewall': self.firewall.status(),
        }

    def new_identity(self) -> None:
        self.tor.get_new_identity()

    def get_site_circuits(self) -> list:
        if not self.tor.is_running:
            return []
        return self.stream_tracker.site_circuits(self.tor.get_circuits())

    @staticmethod
    def check_deps() -> dict[str, bool]:
        return check_dependencies()
