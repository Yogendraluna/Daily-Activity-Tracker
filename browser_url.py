"""Best-effort browser URL capture via Windows UI Automation.

Reads the address-bar (omnibox) value of the focused browser window without any
browser extension. Every call is wrapped so a failure never breaks tracking —
if UI Automation isn't available or the lookup fails, we simply return None and
fall back to the window-title heuristic.
"""
import re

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
