"""Best-effort browser URL capture via Windows UI Automation.

Reads the address-bar (omnibox) value of the focused browser window without any
browser extension. Every call is wrapped so a failure never breaks tracking —
if UI Automation isn't available or the lookup fails, we simply return None and
fall back to the window-title heuristic.
"""
import re
import threading
import time as _time

from applog import get_logger
from config import URL_TIMEOUT

_log = get_logger("url")

_auto = None
_available = None  # None = untried, True/False after first probe

# Pretty names for common domains (else we just use the bare domain).
SITE_NAMES = {
    "youtube.com": "YouTube", "youtu.be": "YouTube",
    "google.com": "Google Search", "bing.com": "Bing",
    "github.com": "GitHub", "gitlab.com": "GitLab",
    "stackoverflow.com": "Stack Overflow", "stackexchange.com": "Stack Exchange",
    "reddit.com": "Reddit", "artstation.com": "ArtStation",
    "medium.com": "Medium", "dev.to": "DEV",
    "chatgpt.com": "ChatGPT (web)", "chat.openai.com": "ChatGPT (web)",
    "claude.ai": "Claude (web)", "gemini.google.com": "Gemini",
    "docs.google.com": "Google Docs", "drive.google.com": "Google Drive",
    "notion.so": "Notion", "figma.com": "Figma",
    "linkedin.com": "LinkedIn", "x.com": "X", "twitter.com": "X",
    "blenderartists.org": "Blender Artists", "docs.blender.org": "Blender Docs",
}


def _mod():
    global _auto, _available
    if _available is False:
        return None
    if _auto is None:
        try:
            import uiautomation as auto
            auto.SetGlobalSearchTimeout(0.5)   # never hang the tracker
            _auto = auto
            _available = True
        except Exception:
            _available = False
            return None
    return _auto


def get_url(hwnd):
    """Return the address-bar text of the browser window `hwnd`, or None."""
    auto = _mod()
    if not auto or not hwnd:
        return None
    try:
        win = auto.ControlFromHandle(hwnd)
        if not win:
            return None
        edit = win.EditControl(searchDepth=18)   # omnibox is the top-most edit
        if not edit.Exists(0, 0):
            return None
        val = (edit.GetValuePattern().Value or "").strip()
        return val or None
    except Exception:
        return None


# --- hang guard -------------------------------------------------------------
# `get_url` is best-effort against *exceptions*, but not against a *hang*, and a
# hang is the dangerous case: UI Automation calls into the browser process over
# COM, which has no timeout, so a busy or remoted browser can block the caller
# forever. That would freeze the tracker loop permanently — the process stays
# alive and only the activity table goes quiet.
_COOLDOWN_BASE = 60.0        # back off this long after a hang...
_COOLDOWN_MAX = 1800.0       # ...doubling each time, up to 30 minutes

_state_lock = threading.Lock()
_cooldown_until = 0.0
_strikes = 0


def get_url_safe(hwnd, timeout=None):
    """`get_url` with a hard deadline. Returns None rather than blocking.

    The lookup runs on a throwaway daemon thread; if it overruns we abandon it
    and back off. An abandoned thread is harmless — a frozen tracker is not.
    """
    global _cooldown_until, _strikes
    timeout = URL_TIMEOUT if timeout is None else timeout

    with _state_lock:
        if _time.time() < _cooldown_until:
            return None                     # still backing off from a hang

    result = [None]

    def _run():
        result[0] = get_url(hwnd)

    worker = threading.Thread(target=_run, daemon=True, name="browser-url")
    worker.start()
    worker.join(timeout)

    if worker.is_alive():
        with _state_lock:
            _strikes += 1
            cooldown = min(_COOLDOWN_BASE * 2 ** (_strikes - 1), _COOLDOWN_MAX)
            _cooldown_until = _time.time() + cooldown
            strikes = _strikes
        _log.warning(
            "address-bar lookup exceeded %.1fs (strike %d) - abandoning the "
            "call and pausing URL capture for %.0fs", timeout, strikes, cooldown)
        return None

    with _state_lock:
        if _strikes:
            _log.info("address-bar lookup recovered after %d strike(s)", _strikes)
        _strikes = 0
    return result[0]


def domain_of(url):
    """Extract a bare domain from an omnibox value, or None if it doesn't look
    like a URL (e.g. a half-typed search query)."""
    if not url:
        return None
    u = url.strip()
    m = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://([^/]+)", u)
    host = m.group(1) if m else u.split("/")[0]
    host = host.split("?")[0].split("#")[0].strip().lower()
    if not host or " " in host or "." not in host:
        return None
    return re.sub(r"^www\.", "", host)


def site_name(url):
    """A friendly project/site label from a URL (e.g. 'YouTube'), or None."""
    dom = domain_of(url)
    if not dom:
        return None
    if dom in SITE_NAMES:
        return SITE_NAMES[dom]
    # registrable-ish domain: last two labels
    parts = dom.split(".")
    base = ".".join(parts[-2:]) if len(parts) >= 2 else dom
    return SITE_NAMES.get(base, dom)
