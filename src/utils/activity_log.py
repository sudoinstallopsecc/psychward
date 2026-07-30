import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_log_dir() -> Path:
    state_home = os.environ.get('XDG_STATE_HOME')
    base = Path(state_home) if state_home else Path.home() / '.local' / 'state'
    return base / 'psych-ward'


class PrivateRotatingFileHandler(RotatingFileHandler):
    """Rotating handler that keeps every file it creates owner-readable only.

    The log records when the user connected, disconnected and rotated identity,
    so it must never be left readable by other local accounts — including the
    files created on rollover, which is why the mode is applied on every open.
    """

    def _open(self):
        stream = super()._open()
        try:
            os.chmod(self.baseFilename, 0o600)
        except OSError:
            pass
        return stream


def create_activity_logger() -> logging.Logger:
    """Return a logger that persists activity events to a rotated log file.

    Falls back to a no-op handler if the log directory/file cannot be created,
    so a filesystem issue never prevents the GUI from working.
    """
    logger = logging.getLogger('psych_ward.activity')
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        logger.propagate = False
        try:
            log_dir = get_log_dir()
            log_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(log_dir, 0o700)
            log_path = log_dir / 'activity.log'
            handler = PrivateRotatingFileHandler(
                log_path, maxBytes=1_000_000, backupCount=3, encoding='utf-8'
            )
            # Tighten anything left behind by an older, more permissive version.
            for stale in log_dir.glob('activity.log*'):
                try:
                    os.chmod(stale, 0o600)
                except OSError:
                    pass
            handler.setFormatter(logging.Formatter('%(asctime)s  %(message)s', datefmt='%Y-%m-%d %H:%M:%S'))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    return logger
