"""File logging for the background threads.

The app normally runs under `pythonw`, where there is no console and `print`
goes nowhere. Anything that has to survive a multi-day run — errors, stalls,
heartbeats — is written to `data/tracker.log` instead, so a failure that only
shows up after days of uptime leaves a trail.
"""
import logging
from logging.handlers import RotatingFileHandler

from config import DATA_DIR

LOG_PATH = DATA_DIR / "tracker.log"

_ROOT = "tracker"
_configured = False


def _configure():
    global _configured
    if _configured:
        return
    _configured = True
    root = logging.getLogger(_ROOT)
    root.setLevel(logging.INFO)
    root.propagate = False              # never echo into the Flask/root logger
    try:
        handler = RotatingFileHandler(
            LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"))
        root.addHandler(handler)
    except Exception as e:                      # read-only disk, locked file, ...
        print(f"[applog] file logging unavailable ({e})")
        root.addHandler(logging.NullHandler())


def get_logger(suffix=None):
    """A logger writing to data/tracker.log. `suffix` names the subsystem."""
    _configure()
    return logging.getLogger(f"{_ROOT}.{suffix}" if suffix else _ROOT)
