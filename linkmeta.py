"""Fetch title / description / favicon for a pasted URL.

Standard library only (urllib + html.parser), matching how llm.py talks to
LM Studio — no new dependency for one feature.

SECURITY — this is the app's only outbound fetch of a *user-supplied* address,
so it is the one place that can be pointed at the local machine. The dashboard
serves privileged endpoints on 127.0.0.1 (report generation, data wipe), and a
pasted link is exactly how someone would try to reach them. Every hop is
therefore resolved to an IP and rejected unless it is public: the initial URL
*and* each redirect target, because a public host is free to 302 to
169.254.169.254 or localhost. Responses are also size-capped and time-boxed so
a hostile or broken server cannot hang the request thread or exhaust memory.
"""
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

# A desktop UA: some sites serve a stub (or 403) to unknown agents, which would
# leave every pasted link with no metadata at all.
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

HTML_TIMEOUT = 7          # seconds per request
ICON_TIMEOUT = 5
MAX_HTML = 512 * 1024     # stop reading the page after this much
MAX_ICON = 256 * 1024
ICON_MIMES = {"image/png", "image/x-icon", "image/vnd.microsoft.icon",
              "image/jpeg", "image/gif", "image/svg+xml", "image/webp"}


class UnsafeURL(ValueError):
    """The URL is malformed, not http(s), or resolves to a non-public address."""


def _assert_safe(url):
    """Allow only http/https pointing at a public IP. Raises UnsafeURL."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL("Only http:// and https:// links can be saved.")
    host = parts.hostname
    if not host:
        raise UnsafeURL("That link has no host name.")
    try:
        infos = socket.getaddrinfo(host, parts.port or
                                   (443 if parts.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise UnsafeURL(f"Could not resolve {host}.")
    for *_rest, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0])
        # Covers loopback, RFC1918, CGNAT, link-local (incl. cloud metadata at
        # 169.254.169.254), multicast and reserved space in one check.
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            raise UnsafeURL(
                f"{host} resolves to a private address ({ip}) — refusing to fetch it.")
    return parts


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    """Re-check every redirect target: the first hop being public says nothing
    about where it forwards to."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _assert_safe(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_GuardedRedirects)


def _get(url, timeout, cap):
    """Fetch a URL, returning (bytes, content_type, final_url). Size-capped."""
    _assert_safe(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": _UA,
        "Accept": "text/html,application/xhtml+xml,image/*;q=0.8,*/*;q=0.5",
        "Accept-Language": "en;q=0.9",
    })
    with _opener.open(req, timeout=timeout) as r:
        return (r.read(cap + 1)[:cap],
                (r.headers.get("Content-Type") or "").lower(),
                r.geturl())


class _HeadParser(HTMLParser):
    """Collects the handful of <head> tags we care about, then stops.

    Parsing is abandoned at </head> (or <body>): metadata never appears later,
    and bailing early keeps a 500 KB page from being walked in full.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.icons = []          # (href, sizes, rel)
        self.title = ""
        self._in_title = False
        self.done = False

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if a.get("href") and any(w in rel for w in ("icon", "mask-icon")):
                self.icons.append((a["href"], a.get("sizes", ""), rel))
        elif tag == "body":
            self.done = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            self.done = True

    def handle_data(self, data):
        if self._in_title and len(self.title) < 300:
            self.title += data


def _decode(raw, content_type):
    m = re.search(r"charset=([\w-]+)", content_type)
    if not m:
        m = re.search(br'charset=["\']?([\w-]+)', raw[:2048], re.I)
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    else:
        enc = m.group(1)
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _clean(s, limit):
    return re.sub(r"\s+", " ", (s or "")).strip()[:limit]


def _pick_icon(icons, base_url):
    """Best declared icon for *display on a dark page*.

    Raster beats SVG here, which is the opposite of the usual advice. An SVG
    favicon loaded through <img> renders in secure static mode: page CSS does
    not reach it, so `currentColor` and any prefers-color-scheme rules inside
    collapse to the document default and the icon paints flat black. A PNG or
    ICO carries its real colours in the file. SVG is kept only as a fallback.
    """
    best, best_score = None, -1
    for href, sizes, rel in icons:
        low = href.lower()
        if low.startswith("data:"):
            continue                       # inline icons: not worth decoding
        px = 0
        m = re.match(r"(\d+)x(\d+)", (sizes or "").strip().lower())
        if m:
            px = int(m.group(1))
        elif "apple-touch" in rel:
            px = 180                       # unsized but conventionally large
        score = min(px, 512)
        if low.endswith(".svg") or "mask-icon" in rel:
            score -= 1000                  # last resort, see docstring
        if score > best_score:
            best, best_score = href, score
    return urllib.parse.urljoin(base_url, best) if best else None


def icon_is_dark(raw, mime=""):
    """True when the icon is essentially a dark glyph, so the UI must sit it on
    a light plate to be visible at all.

    Plenty of favicons are black-on-transparent because they were drawn for a
    light browser tab — rendered as-is on a dark dashboard they vanish. This is
    a legibility question, not a colour-accuracy one: the bytes are correct,
    the background they land on is what is wrong.
    """
    if not raw:
        return False
    if "svg" in (mime or "") or raw[:200].lstrip()[:5] in (b"<svg ", b"<?xml"):
        txt = raw[:4000].decode("utf-8", "replace").lower()
        if "currentcolor" in txt:
            return True                    # resolves to black inside <img>
        hexes = re.findall(r"#([0-9a-f]{3,6})\b", txt)
        if not hexes:
            return True                    # no explicit colour -> paints black
        def lum(h):
            if len(h) == 3:
                h = "".join(c * 2 for c in h)
            if len(h) != 6:
                return 255
            r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
        return max(lum(h) for h in hexes) < 90
    try:
        from PIL import Image
        import io as _io
        im = Image.open(_io.BytesIO(raw)).convert("RGBA")
    except Exception:
        return False
    px = [p for p in im.get_flattened_data()] if hasattr(im, "get_flattened_data") \
        else list(im.getdata())
    opaque = [p for p in px if p[3] > 40]
    if not opaque:
        return False
    avg = sum(0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2] for p in opaque) / len(opaque)
    return avg < 70


def _sniff_image(raw):
    """Identify an image from its magic bytes, or None.

    Content-Type cannot be trusted for favicons: plenty of servers answer
    /favicon.ico with `null`, `application/octet-stream` or nothing at all, and
    rejecting on the header alone throws away perfectly good icons. The bytes
    are the only reliable signal — and they also catch the opposite case, an
    HTML 404 page served with a 200 status and an image content type.
    """
    if not raw:
        return None
    if raw[:4] == b"\x00\x00\x01\x00":
        return "image/x-icon"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    head = raw[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:2048].lower()):
        return "image/svg+xml"
    return None


def fetch_icon(url):
    """Return (bytes, mime) for a favicon, or (None, None)."""
    try:
        raw, ctype, _ = _get(url, ICON_TIMEOUT, MAX_ICON)
    except Exception:
        return None, None
    sniffed = _sniff_image(raw)
    if not sniffed:
        return None, None                 # not an image, whatever the header says
    declared = ctype.split(";")[0].strip()
    # Prefer the declared type when it agrees that this is an image (it can be
    # more specific), otherwise trust the bytes.
    mime = declared if declared.startswith("image/") else sniffed
    return raw, mime


def fetch(url):
    """Return a metadata dict for `url`. Raises UnsafeURL for blocked targets.

    Never raises for an ordinary network failure — a site that is down should
    still be savable, just without the description.
    """
    url = (url or "").strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "https://" + url            # bare "example.com" pastes
    _assert_safe(url)                     # raise before any network call

    out = {"url": url, "final_url": url, "title": "", "description": "",
           "site_name": "", "icon": None, "icon_mime": None, "error": None}

    html = None
    try:
        raw, ctype, final = _get(url, HTML_TIMEOUT, MAX_HTML)
        out["final_url"] = final
        if "html" in ctype or not ctype:
            html = _decode(raw, ctype)
    except UnsafeURL:
        raise
    except Exception as e:
        out["error"] = f"Could not reach the site ({type(e).__name__})."

    host = urllib.parse.urlsplit(out["final_url"]).hostname or ""
    if html:
        p = _HeadParser()
        try:
            p.feed(html)
        except Exception:
            pass                          # malformed markup: keep what we got
        m = p.meta
        out["title"] = _clean(m.get("og:title") or m.get("twitter:title")
                              or p.title, 200)
        out["description"] = _clean(
            m.get("og:description") or m.get("twitter:description")
            or m.get("description"), 400)
        out["site_name"] = _clean(m.get("og:site_name")
                                  or m.get("application-name"), 80)
        icon_url = _pick_icon(p.icons, out["final_url"])
    else:
        icon_url = None

    # Fall back to the well-known location before giving up on an icon.
    if not icon_url and host:
        parts = urllib.parse.urlsplit(out["final_url"])
        icon_url = f"{parts.scheme}://{parts.netloc}/favicon.ico"
    if icon_url:
        try:
            out["icon"], out["icon_mime"] = fetch_icon(icon_url)
        except UnsafeURL:
            pass                          # icon on a private host: just skip it

    if not out["title"]:
        out["title"] = host or out["url"]
    if not out["site_name"]:
        out["site_name"] = host.removeprefix("www.")
    return out
