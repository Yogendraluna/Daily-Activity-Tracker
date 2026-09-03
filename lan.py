"""LAN capture: the one part of this app reachable from another device.

The dashboard is localhost-only by design — it has no login and serves months
of activity history, calendar events and destructive test endpoints. So rather
than opening it up, this module defines a deliberately tiny surface: a capture
page and a note-posting endpoint, nothing else.

Three things must all hold before a non-local request is served:
  * LAN capture is switched on,
  * the caller is on a private (RFC1918) address, not a routable one,
  * the caller presents the pairing token.

The token lives in data/ beside the other secrets and is generated once.
"""
import ipaddress
import os
import secrets
import socket

from config import DATA_DIR, PORT

TOKEN_FILE = DATA_DIR / "lan_token.txt"
COOKIE = "aitodo_note_token"

# Only these paths are ever answered for a non-local caller. Everything else —
# reports, activity, todos, plugins, the test tools — stays localhost-only.
CAPTURE_PREFIXES = ("/m", "/api/notes", "/ca")


FLAG_FILE = DATA_DIR / "lan_on"

# Presence of the flag file is the switch. A file rather than an env var
# because the env var only lived for one launch: starting the app normally
# (run.bat, autostart, the tray) came up with capture off and every request
# from the phone answered "forbidden host".
def enabled():
    """LAN capture is opt-in and persists across restarts."""
    env = os.environ.get("AI_TODO_LAN", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False          # explicit env override still wins, both ways
    try:
        return FLAG_FILE.exists()
    except Exception:
        return False


def set_enabled(on):
    """Turn LAN capture on or off for good. Binding only changes on restart."""
    try:
        if on:
            FLAG_FILE.write_text("on", encoding="utf-8")
        elif FLAG_FILE.exists():
            FLAG_FILE.unlink()
        return True
    except Exception:
        return False


def token():
    """The pairing token, created on first use and reused thereafter."""
    try:
        if TOKEN_FILE.exists():
            t = TOKEN_FILE.read_text(encoding="utf-8").strip()
            if t:
                return t
        t = secrets.token_urlsafe(16)
        TOKEN_FILE.write_text(t, encoding="utf-8")
        return t
    except Exception:
        # Never crash startup over this; a blank token fails the check closed.
        return ""


def is_capture_path(path):
    p = (path or "").rstrip("/") or "/"
    return any(p == pre or p.startswith(pre + "/") for pre in CAPTURE_PREFIXES)


def is_private_addr(addr):
    """True only for RFC1918 / link-local space — a phone on the same WiFi.
    A routable source address means the request came from outside the LAN and
    is refused regardless of the token."""
    try:
        ip = ipaddress.ip_address((addr or "").split("%")[0])
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def lan_ip():
    """This machine's address on the LAN. The UDP 'connect' sends no packets —
    it just asks the routing table which interface would be used."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


TLS_PORT = PORT + 1


def capture_url(secure=False):
    """The full link to type (or scan) on the phone, token included.

    The https variant is the one that can offer a microphone: browsers only
    expose getUserMedia and speech recognition in a secure context.
    """
    if secure:
        return f"https://{lan_ip()}:{TLS_PORT}/m?k={token()}"
    return f"http://{lan_ip()}:{PORT}/m?k={token()}"


def ca_url():
    """Where the phone downloads the certificate authority to trust."""
    return f"http://{lan_ip()}:{PORT}/ca?k={token()}"


def check_token(request):
    """Constant-time compare, from either the header or the query string."""
    want = token()
    # The cookie matters most: a plain page reload is a navigation, which
    # carries neither a custom header nor the query string the link arrived
    # with, so without it every refresh of /m was rejected.
    got = (request.headers.get("X-Note-Token")
           or request.args.get("k")
           or request.cookies.get(COOKIE) or "").strip()
    return bool(want) and secrets.compare_digest(want, got)


DENY_LOG = DATA_DIR / "lan_denied.log"


def log_denied(why, request):
    """Append one line explaining a refusal, newest last. Capped so a scanner
    hammering the port cannot fill the disk."""
    import datetime
    try:
        line = (f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  "
                f"from={request.remote_addr}  host={request.host}  "
                f"{request.method} {request.full_path}  ->  {why}\n")
        existing = ""
        if DENY_LOG.exists():
            existing = DENY_LOG.read_text(encoding="utf-8", errors="replace")
            existing = "".join(existing.splitlines(True)[-200:])
        DENY_LOG.write_text(existing + line, encoding="utf-8")
    except Exception:
        pass
