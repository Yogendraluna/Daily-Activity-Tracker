"""User settings: what the Settings and Setup screens change.

`get()` is the only way to read one. Order: environment variable, saved value,
default. Saved values live in the `settings` table, so they are part of the
database backups. A bad or unreadable value is logged once and the default is
used instead: a setting must never be able to stop tracking.
"""
import copy
import json
import os
import re
import sqlite3
import threading
from datetime import date, time
from urllib.parse import urlparse

import database
from applog import get_logger

_log = get_logger("settings")

DEFAULTS = {
    "setup_done": False,
    "track_from": "09:00",          # None = all day
    "report_time": "18:00",
    "idle_minutes": 3,
    "project_roots": [],            # [{"path": ..., "kind": "children"|"single"}]
    "ignored_folders": [],
    "extra_leisure_apps": [],
    "extra_game_folders": [],
    "ai_enabled": False,
    "ai_enabled_since": None,       # day AI was last switched on
    "ai_url": "http://localhost:1234/v1",
    "ai_model": "",                 # "" = pick automatically
}

ENV_NAMES = {
    "track_from": "AI_TODO_WORK_START",
    "report_time": "AI_TODO_REPORT_TIME",
    "idle_minutes": "AI_TODO_IDLE_THRESHOLD",       # in SECONDS, see idle_seconds
    "ai_url": "LM_STUDIO_URL",
    "ai_model": "LM_STUDIO_MODEL",
}


class SettingError(ValueError):
    """A value that cannot be saved. The message is shown to the user."""


# ---------------------------------------------------------------------------
# Validation: each returns the clean value or raises SettingError
# ---------------------------------------------------------------------------
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def _clean_time(v):
    m = _TIME_RE.match(v.strip()) if isinstance(v, str) else None
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise SettingError("Enter a time such as 09:00.")
    return f"{int(m[1]):02d}:{m[2]}"


def _clean_bool(v):
    if not isinstance(v, bool):
        raise SettingError("Choose on or off.")
    return v


def _clean_idle(v):
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 60:
        raise SettingError("Enter a whole number of minutes from 1 to 60.")
    return v


def _clean_texts(v):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise SettingError("Expected a list of names.")
    return [x.strip() for x in v if x.strip()]


def _clean_roots(v):
    if not isinstance(v, list):
        raise SettingError("Expected a list of folders.")
    out = []
    for r in v:
        if (not isinstance(r, dict) or not isinstance(r.get("path"), str)
                or not r["path"].strip() or r.get("kind") not in ("children", "single")):
            raise SettingError("A project folder needs a path and a type.")
        out.append({"path": r["path"].strip(), "kind": r["kind"]})
    return out


def _clean_url(v):
    v = v.strip().rstrip("/") if isinstance(v, str) else ""
    try:
        parts = urlparse(v)
        ok = parts.scheme in ("http", "https") and bool(parts.hostname)
        parts.port                      # raises ValueError on a bad port
    except ValueError:
        ok = False
    if not ok:
        raise SettingError("Enter an address that starts with http:// or https://.")
    return v


def _clean_model(v):
    if not isinstance(v, str):
        raise SettingError("Choose a model.")
    return v.strip()[:200]


def _clean_day(v):
    if v is None:
        return None
    try:
        return date.fromisoformat(v).isoformat()
    except (TypeError, ValueError):
        raise SettingError("Expected a date.") from None


_CLEAN = {
    "setup_done": _clean_bool,
    "track_from": lambda v: None if v is None else _clean_time(v),
    "report_time": _clean_time,
    "idle_minutes": _clean_idle,
    "project_roots": _clean_roots,
    "ignored_folders": _clean_texts,
    "extra_leisure_apps": _clean_texts,
    "extra_game_folders": _clean_texts,
    "ai_enabled": _clean_bool,
    "ai_enabled_since": _clean_day,
    "ai_url": _clean_url,
    "ai_model": _clean_model,
}

# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
_lock = threading.RLock()
_saved = None               # {key: clean value}, loaded on first use
_warned = set()
_listeners = {}


def _warn_once(key, message, *args):
    if key not in _warned:
        _warned.add(key)
        _log.warning(message, *args)


def reset_cache():
    global _saved
    with _lock:
        _saved = None
        _warned.clear()


def _load():
    """The saved values. The tracker asks every few seconds, so they are kept
    in memory and only read from the database once."""
    global _saved
    with _lock:
        if _saved is not None:
            return _saved
        try:
            with database.get_conn() as conn:
                rows = conn.execute("SELECT key, value FROM settings").fetchall()
        except sqlite3.Error as e:
            # Not cached: the table appears once init_db() has run.
            _warn_once("*", "saved settings unavailable (%s); using defaults", e)
            return {}
        out = {}
        for r in rows:
            if r["key"] not in _CLEAN:
                continue
            try:
                out[r["key"]] = clean(r["key"], json.loads(r["value"]))
            except ValueError as e:     # bad JSON or SettingError
                _warn_once(r["key"], "ignoring saved setting %s: %s", r["key"], e)
        _saved = out
        return out


def _env_seconds(raw):
    try:
        n = int(raw)
    except ValueError:
        raise SettingError("not a number of seconds") from None
    if n < 1:
        raise SettingError("must be at least 1 second")
    return n


def _env(key):
    """(variable name, clean value) when a usable override is set, else None."""
    name = ENV_NAMES.get(key)
    raw = os.environ.get(name, "").strip() if name else ""
    if not raw:
        return None
    try:
        if key == "idle_minutes":
            return name, max(1, round(_env_seconds(raw) / 60))
        return name, _CLEAN[key](raw)
    except SettingError as e:
        _warn_once(name, "ignoring %s=%r: %s", name, raw, e)
        return None


def get(key):
    default = DEFAULTS[key]             # a typo in code should fail loudly
    env = _env(key)
    if env:
        return env[1]
    return copy.deepcopy(_load().get(key, default))


def env_name(key):
    """The environment variable currently overriding this setting, or None."""
    env = _env(key)
    return env[0] if env else None


def is_saved(key):
    return key in _load()


def _as_time(text):
    h, m = text.split(":")
    return time(int(h), int(m))


def track_from():
    """When tracking starts each day, or None for all day."""
    v = get("track_from")
    return None if v is None else _as_time(v)


def report_time():
    return _as_time(get("report_time"))


def idle_seconds():
    """Seconds without input before a break. The environment override has
    always been in seconds, finer than the minutes on the screen."""
    if env_name("idle_minutes"):
        return _env_seconds(os.environ[ENV_NAMES["idle_minutes"]].strip())
    return get("idle_minutes") * 60


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------
def subscribe(key, callback):
    """Call `callback(new_value)` after each save of `key`."""
    _listeners.setdefault(key, []).append(callback)


def _save(changes):
    """Write already-clean values in one transaction."""
    with _lock:
        with database.get_conn() as conn:
            conn.executemany(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [(k, json.dumps(v)) for k, v in changes.items()])
        if _saved is not None:
            _saved.update(copy.deepcopy(changes))


def adopt_existing_install(today):
    """Keep an install from before the Settings screen working as it did.

    One with recorded activity but no saved settings gets the hours that used
    to be built in, AI on, and no setup screen. Returns whether it did so.
    """
    with database.get_conn() as conn:
        used = conn.execute("SELECT 1 FROM activity LIMIT 1").fetchone()
        saved = conn.execute("SELECT 1 FROM settings LIMIT 1").fetchone()
    if saved:
        return False
    if not used:
        # Mark a new install, or its first day of use would make it look like
        # an old one at the next launch.
        _save({"setup_done": False})
        return False
    _save({"setup_done": True, "track_from": "10:00", "report_time": "18:30",
           "ai_enabled": True, "ai_enabled_since": today})
    _log.info("existing install: kept its previous hours and AI reports")
    return True


def clean(key, value):
    """The value as it would be saved, without saving. Raises SettingError."""
    if key not in _CLEAN:
        raise SettingError("Unknown setting.")
    return _CLEAN[key](value)


def set(key, value):
    """Validate and save. Returns the value as saved; raises SettingError."""
    value = clean(key, value)
    changes = {key: value}
    with _lock:
        if key == "ai_enabled" and value and not _load().get("ai_enabled"):
            changes["ai_enabled_since"] = date.today().isoformat()
        _save(changes)
    for callback in list(_listeners.get(key, ())):
        try:
            callback(copy.deepcopy(value))
        except Exception:
            _log.exception("applying a new %s failed", key)
    return copy.deepcopy(value)
