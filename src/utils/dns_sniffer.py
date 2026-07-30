import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from collections import deque, OrderedDict
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

MAX_RESOLVED_ENTRIES = 2000


def _matches_query(query: bytes, response: bytes) -> bool:
    """A reply is only accepted if its transaction ID matches the question."""
    return len(query) >= 2 and len(response) >= 2 and query[:2] == response[:2]


@dataclass
class DnsRecord:
    domain: str
    timestamp: datetime
    qtype: str = 'A'
    status: str = 'ok'


QTYPE_MAP = {
    1: 'A', 2: 'NS', 5: 'CNAME', 6: 'SOA', 15: 'MX',
    16: 'TXT', 28: 'AAAA', 33: 'SRV', 255: 'ANY',
}


class DnsSniffer:
    def __init__(self, listen_addr='127.0.0.1', listen_port=15353,
                 upstream_addr='127.0.0.1', upstream_port=18853):
        self.listen_addr = listen_addr
        self.listen_port = listen_port
        self.upstream = (upstream_addr, upstream_port)
        self._running = False
        self._thread: threading.Thread | None = None
        self._tcp_thread: threading.Thread | None = None
        self._tcp_socket: socket.socket | None = None
        self._records: deque[DnsRecord] = deque(maxlen=1_000)
        self._records_lock = threading.Lock()
        self._resolved: OrderedDict[str, tuple[str, datetime]] = OrderedDict()
        self._resolved_lock = threading.Lock()
        self._ready = threading.Event()
        self._startup_error: OSError | None = None
        self._forward_slots = threading.BoundedSemaphore(32)
        self._forward_executor: ThreadPoolExecutor | None = None
        self.callbacks: list[Callable[[DnsRecord], None]] = []

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def records(self) -> list[DnsRecord]:
        with self._records_lock:
            return list(self._records)

    def start(self) -> None:
        if self._running:
            return
        self._ready.clear()
        self._startup_error = None

        tcp_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            tcp_socket.bind((self.listen_addr, self.listen_port))
            tcp_socket.listen(16)
            tcp_socket.settimeout(1.0)
        except OSError as error:
            tcp_socket.close()
            raise RuntimeError(f'DNS sniffer could not bind: {error}')
        self._tcp_socket = tcp_socket

        self._running = True
        self._forward_executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix='dns-forward')
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._tcp_thread = threading.Thread(target=self._run_tcp, daemon=True)
        self._tcp_thread.start()
        if not self._ready.wait(timeout=2):
            self.stop()
            raise RuntimeError('DNS sniffer did not become ready')
        if self._startup_error:
            error = self._startup_error
            self.stop()
            raise RuntimeError(f'DNS sniffer could not bind: {error}')

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        if self._tcp_thread:
            self._tcp_thread.join(timeout=3)
            self._tcp_thread = None
        if self._tcp_socket:
            self._tcp_socket.close()
            self._tcp_socket = None
        if self._forward_executor:
            self._forward_executor.shutdown(wait=False, cancel_futures=True)
            self._forward_executor = None

    def clear(self) -> None:
        with self._records_lock:
            self._records.clear()
        with self._resolved_lock:
            self._resolved.clear()

    def resolve_ip(self, ip: str) -> str | None:
        with self._resolved_lock:
            entry = self._resolved.get(ip)
            return entry[0] if entry else None

    def resolved_snapshot(self) -> dict[str, tuple[str, datetime]]:
        with self._resolved_lock:
            return dict(self._resolved)

    def _run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1.0)
        try:
            sock.bind((self.listen_addr, self.listen_port))
            self._ready.set()
            while self._running:
                try:
                    data, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break

                domain, qtype = self._parse_query(data)
                if domain:
                    rec = DnsRecord(
                        domain=domain,
                        timestamp=datetime.now(),
                        qtype=qtype,
                    )
                    with self._records_lock:
                        self._records.append(rec)
                    for callback in tuple(self.callbacks):
                        try:
                            callback(rec)
                        except Exception:
                            pass

                if self.upstream and self._forward_executor and self._forward_slots.acquire(blocking=False):
                    self._forward_executor.submit(self._forward_query, sock, data, addr)
        except OSError as error:
            print(f'[DnsSniffer] Cannot bind: {error}')
            self._startup_error = error
            self._running = False
            self._ready.set()
        finally:
            sock.close()

    def _forward_query(self, client_socket: socket.socket, data: bytes, client_addr) -> None:
        upstream_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        upstream_socket.settimeout(3.0)
        try:
            # connect() so the kernel drops datagrams from anyone but the
            # resolver: an unconnected socket accepts a reply from any local
            # process, which is enough to race in a forged DNS answer.
            upstream_socket.connect(self.upstream)
            upstream_socket.send(data)
            deadline = time.monotonic() + 3.0
            while True:
                response = upstream_socket.recv(4096)
                if _matches_query(data, response):
                    break
                # Wrong transaction ID: a spoofed or stale reply. Keep waiting
                # for the real one rather than passing it to the client.
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                upstream_socket.settimeout(remaining)
            client_socket.sendto(response, client_addr)
            self._record_resolution(data, response)
        except OSError:
            pass
        finally:
            upstream_socket.close()
            self._forward_slots.release()

    def _run_tcp(self) -> None:
        tcp_socket = self._tcp_socket
        if not tcp_socket:
            return
        while self._running:
            try:
                client_socket, _addr = tcp_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if self._forward_executor:
                self._forward_executor.submit(self._handle_tcp_client, client_socket)
            else:
                client_socket.close()

    def _handle_tcp_client(self, client_socket: socket.socket) -> None:
        upstream_socket = None
        try:
            client_socket.settimeout(3.0)
            length_prefix = self._recv_exact(client_socket, 2)
            if not length_prefix:
                return
            message_length = struct.unpack('!H', length_prefix)[0]
            message = self._recv_exact(client_socket, message_length)
            if not message:
                return

            domain, qtype = self._parse_query(message)
            if domain:
                rec = DnsRecord(domain=domain, timestamp=datetime.now(), qtype=qtype)
                with self._records_lock:
                    self._records.append(rec)
                for callback in tuple(self.callbacks):
                    try:
                        callback(rec)
                    except Exception:
                        pass

            if not self.upstream:
                return
            upstream_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            upstream_socket.settimeout(3.0)
            upstream_socket.connect(self.upstream)
            upstream_socket.sendall(length_prefix + message)
            response_prefix = self._recv_exact(upstream_socket, 2)
            if not response_prefix:
                return
            response_length = struct.unpack('!H', response_prefix)[0]
            response = self._recv_exact(upstream_socket, response_length)
            if response and _matches_query(message, response):
                client_socket.sendall(response_prefix + response)
                self._record_resolution(message, response)
        except OSError:
            pass
        finally:
            client_socket.close()
            if upstream_socket:
                upstream_socket.close()

    @staticmethod
    def _recv_exact(sock: socket.socket, size: int) -> bytes | None:
        chunks = bytearray()
        while len(chunks) < size:
            chunk = sock.recv(size - len(chunks))
            if not chunk:
                return None
            chunks.extend(chunk)
        return bytes(chunks)

    def _record_resolution(self, query: bytes, response: bytes) -> None:
        domain, _qtype = self._parse_query(query)
        if not domain:
            return
        ips = self._parse_answers(response)
        if not ips:
            return
        now = datetime.now()
        with self._resolved_lock:
            for ip in ips:
                self._resolved[ip] = (domain, now)
                self._resolved.move_to_end(ip)
            while len(self._resolved) > MAX_RESOLVED_ENTRIES:
                self._resolved.popitem(last=False)

    @staticmethod
    def _skip_name(data: bytes, pos: int) -> int:
        while pos < len(data):
            length = data[pos]
            if length == 0:
                return pos + 1
            if length & 0xC0:
                return pos + 2
            pos += 1 + length
        return pos

    def _parse_answers(self, data: bytes) -> list[str]:
        try:
            if len(data) < 12:
                return []
            qdcount, ancount = struct.unpack('!HH', data[4:8])
            pos = 12
            for _ in range(qdcount):
                pos = self._skip_name(data, pos)
                pos += 4
            ips = []
            for _ in range(ancount):
                pos = self._skip_name(data, pos)
                if pos + 10 > len(data):
                    break
                rtype, _rclass, _ttl, rdlength = struct.unpack('!HHIH', data[pos:pos + 10])
                pos += 10
                if pos + rdlength > len(data):
                    break
                rdata = data[pos:pos + rdlength]
                if rtype == 1 and len(rdata) == 4:
                    ips.append(socket.inet_ntoa(rdata))
                elif rtype == 28 and len(rdata) == 16:
                    ips.append(socket.inet_ntop(socket.AF_INET6, rdata))
                pos += rdlength
            return ips
        except Exception:
            return []

    def _parse_query(self, data: bytes):
        try:
            if len(data) < 12:
                return None, '?'
            pos = 12
            labels = []
            while pos < len(data):
                length = data[pos]
                if length == 0:
                    pos += 1
                    break
                if length & 0xC0:
                    pos += 2
                    break
                pos += 1
                if pos + length > len(data):
                    return None, '?'
                label = data[pos:pos+length].decode('ascii', errors='replace')
                labels.append(label)
                pos += length
            if not labels:
                return None, '?'
            if pos + 4 > len(data):
                return '.'.join(labels), '?'
            qtype_raw = struct.unpack('!H', data[pos:pos+2])[0]
            qtype = QTYPE_MAP.get(qtype_raw, f'type={qtype_raw}')
            return '.'.join(labels), qtype
        except Exception:
            return None, '?'
