"""Client side of the privileged helper.

Owns the helper subprocess, reads its newline-delimited JSON stream, routes
events to subscribers and matches replies to their requests.
"""

import json
import itertools
import queue
import subprocess
import threading
from pathlib import Path
from typing import Callable


SERVICE_SCRIPT_PATH = Path(__file__).parent.parent / 'scripts' / 'psych-ward-service.sh'
REQUEST_TIMEOUT = 45


class ControlBridge:
    def __init__(self):
        self._process: subprocess.Popen | None = None
        self._ids = itertools.count(1)
        self._pending: dict[int, queue.Queue] = {}
        self._pending_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self.event_callbacks: list[Callable[[dict], None]] = []

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def ensure_started(self) -> tuple[bool, str]:
        """Launch the helper if it isn't up yet. Prompts for authentication once."""
        with self._start_lock:
            if self.is_running:
                return True, ''
            try:
                process = subprocess.Popen(
                    ['pkexec', str(SERVICE_SCRIPT_PATH), 'daemon'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, bufsize=1,
                )
            except FileNotFoundError:
                return False, 'pkexec not found. Install policykit-1.'
            self._process = process
            threading.Thread(target=self._read_loop, args=(process,), daemon=True).start()
            reply = self.request('ping', timeout=30)
            if reply is None or not reply.get('ok'):
                self.stop()
                return False, 'The privileged helper did not start (authentication cancelled?)'
            return True, ''

    def stop(self) -> None:
        process, self._process = self._process, None
        if not process:
            return
        try:
            if process.stdin:
                process.stdin.write(json.dumps({'command': 'quit'}) + '\n')
                process.stdin.flush()
                process.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.terminate()

    def request(self, command: str, timeout: int = REQUEST_TIMEOUT) -> dict | None:
        process = self._process
        if process is None or process.poll() is not None:
            return None
        request_id = next(self._ids)
        inbox: queue.Queue = queue.Queue(maxsize=1)
        with self._pending_lock:
            self._pending[request_id] = inbox
        try:
            process.stdin.write(json.dumps({'id': request_id, 'command': command}) + '\n')
            process.stdin.flush()
        except (OSError, ValueError):
            with self._pending_lock:
                self._pending.pop(request_id, None)
            return None
        try:
            return inbox.get(timeout=timeout)
        except queue.Empty:
            return None
        finally:
            with self._pending_lock:
                self._pending.pop(request_id, None)

    def _read_loop(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            kind = payload.get('type')
            if kind == 'reply':
                with self._pending_lock:
                    inbox = self._pending.get(payload.get('id'))
                if inbox:
                    try:
                        inbox.put_nowait(payload)
                    except queue.Full:
                        pass
            elif kind == 'event':
                for callback in tuple(self.event_callbacks):
                    try:
                        callback(payload)
                    except Exception:
                        pass
        # The helper exited (killed, or authentication was cancelled).
        with self._pending_lock:
            pending, self._pending = self._pending, {}
        for inbox in pending.values():
            try:
                inbox.put_nowait(None)
            except queue.Full:
                pass
