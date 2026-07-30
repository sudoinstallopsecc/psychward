from src.service_manager import PrivacyServiceManager


class DNSCryptManager:
    def __init__(self, services: PrivacyServiceManager):
        self.services = services

    @property
    def is_running(self) -> bool:
        return self.services.is_dnscrypt_running()

    def start(self) -> None:
        result = self.services.start_all()
        if not result['success']:
            raise RuntimeError(result['output'])

    def stop(self) -> None:
        result = self.services.stop_all()
        if not result['success']:
            raise RuntimeError(result['output'])

    def restart(self) -> None:
        self.stop()
        self.start()

    def get_info(self) -> dict:
        if not self.is_running:
            return {'status': 'stopped'}
        return {'status': 'running'}
