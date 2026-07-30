from dataclasses import dataclass
from datetime import datetime


@dataclass
class SiteCircuit:
    domain: str
    target_address: str
    exit_nickname: str
    circ_id: str
    since: datetime


class StreamTracker:
    """Correlates live Tor streams with resolved domains and the exit relay serving them."""

    def __init__(self, services, dns_sniffer):
        self.services = services
        self.dns_sniffer = dns_sniffer
        self._first_seen: dict[str, datetime] = {}

    def site_circuits(self, circuits: list[dict]) -> list[SiteCircuit]:
        exit_by_circ = {}
        for circuit in circuits:
            if circuit.get('status') != 'BUILT' or not circuit.get('path'):
                continue
            last_hop = circuit['path'][-1]
            nickname = last_hop[1] if len(last_hop) > 1 else last_hop[0]
            exit_by_circ[str(circuit.get('id'))] = nickname

        now = datetime.now()
        seen_domains: set[str] = set()
        rows: list[SiteCircuit] = []
        for stream in self.services.tor_streams():
            if stream.get('status') != 'SUCCEEDED':
                continue
            address = stream.get('target_address')
            if not address:
                continue
            domain = self.dns_sniffer.resolve_ip(address)
            if not domain or domain in seen_domains:
                continue
            seen_domains.add(domain)
            circ_id = str(stream.get('circ_id'))
            first_seen = self._first_seen.setdefault(domain, now)
            rows.append(SiteCircuit(
                domain=domain,
                target_address=address,
                exit_nickname=exit_by_circ.get(circ_id, '—'),
                circ_id=circ_id,
                since=first_seen,
            ))

        for stale in list(self._first_seen):
            if stale not in seen_domains:
                del self._first_seen[stale]

        rows.sort(key=lambda r: r.since, reverse=True)
        return rows
