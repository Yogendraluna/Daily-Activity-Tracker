"""Now-playing via the Windows media session (SMTC), plus cover-art theming.

Windows publishes whatever the Spotify desktop app is playing through the
System Media Transport Controls, so the dashboard can read the track, the play
state and the album art with no OAuth, no Spotify developer account and no
network — which keeps the app local-first. Any other player that registers with
SMTC (browser audio, VLC, YouTube Music) works through the same path.

The cover art also drives the UI accent: `palette_for()` pulls the most vibrant
colour out of the artwork and then *clamps it for contrast*, because an accent
lifted from arbitrary album art will otherwise land on unreadable values.
"""
import asyncio
import colorsys
import io
import threading

_LOG_NAME = "nowplaying"

try:
    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _Manager,
    )
    from winsdk.windows.storage.streams import DataReader
    _AVAILABLE = True
except Exception:                                   # not Windows, or winsdk missing
    _Manager = None
    _AVAILABLE = False

from applog import get_logger

_log = get_logger(_LOG_NAME)

# Prefer Spotify when several apps have a media session (a browser tab playing
# video also registers one). Anything else is still shown if Spotify is absent.
_PREFERRED = "spotify"

_STATUS = {0: "closed", 1: "opened", 2: "changing", 3: "stopped", 4: "paused", 5: "playing"}


# ---------------------------------------------------------------------------
# One event loop on one thread.
#
# winsdk is async and talks COM. Flask serves each request on a different
# worker thread, so spinning up a fresh loop per request would re-initialise
# COM constantly and occasionally race. Instead every call is marshalled onto a
# single long-lived loop.
# ---------------------------------------------------------------------------
_loop = None
_loop_lock = threading.Lock()


def _get_loop():
    global _loop
    with _loop_lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True,
                             name="nowplaying-loop").start()
        return _loop


def _run(coro, timeout=4.0):
    """Run a coroutine on the shared loop and wait for it, with a hard timeout
    so a wedged media session can never block a dashboard request."""
    if not _AVAILABLE:
        coro.close()        # close it, else Python warns about a stray coroutine
        return None
    try:
        return asyncio.run_coroutine_threadsafe(coro, _get_loop()).result(timeout)
    except Exception as e:
        _log.debug("media session call failed: %s", e)
        return None


# ---------------------------------------------------------------------------
# Session access
# ---------------------------------------------------------------------------
async def _session():
    mgr = await _Manager.request_async()
    sessions = list(mgr.get_sessions())
    for s in sessions:
        if _PREFERRED in (s.source_app_user_model_id or "").lower():
            return s
    cur = mgr.get_current_session()
    return cur or (sessions[0] if sessions else None)


def _age(ts):
    """Seconds since a winsdk timestamp, or 0 if it is unusable.

    Clamped: a stale or clock-skewed timestamp must never push the playhead to
    an absurd position.
    """
    try:
        if ts is None or getattr(ts, "year", 1601) <= 1601:
            return 0.0
        from datetime import datetime, timezone
        delta = (datetime.now(timezone.utc) - ts).total_seconds()
        return delta if 0 <= delta < 3600 else 0.0
    except Exception:
        return 0.0


def _secs(v):
    """Seconds from a winsdk time value.

    winsdk projects WinRT TimeSpan as datetime.timedelta, but older/other
    bindings expose a raw `.duration` in 100ns ticks — accept either.
    """
    if hasattr(v, "total_seconds"):
        return v.total_seconds()
    return getattr(v, "duration", 0) / 10_000_000


async def _snapshot():
    s = await _session()
    if s is None:
        return {"available": True, "playing": False, "track": None}

    info = await s.try_get_media_properties_async()
    pb = s.get_playback_info()
    status = _STATUS.get(int(pb.playback_status), "unknown")

    # Spotify keeps republishing playback_status=Playing while actually paused,
    # so it cannot be trusted on its own. The transport flags are definitive:
    # only a playing session offers Pause, only a paused one offers Play. When
    # a player enables both (or neither) fall back to the reported status.
    playing = status == "playing"
    try:
        can_pause = bool(pb.controls.is_pause_enabled)
        can_play = bool(pb.controls.is_play_enabled)
        if can_pause != can_play:
            playing = can_pause
    except Exception as e:
        _log.debug("transport flags unavailable: %s", e)

    pos = dur = 0
    try:
        tl = s.get_timeline_properties()
        pos = _secs(tl.position)
        dur = _secs(tl.end_time) - _secs(tl.start_time)
        # SMTC reports position as a *snapshot* taken at last_updated_time, not
        # a running counter — Spotify only republishes it on seek/pause/track
        # change. Without extrapolating, every poll would drag the progress bar
        # back to whenever that snapshot was taken.
        if playing:
            pos += _age(tl.last_updated_time)
        pos = max(0.0, min(pos, dur) if dur > 0 else pos)
        pos, dur = int(pos), int(max(0.0, dur))
    except Exception as e:
        _log.debug("timeline unavailable: %s", e)      # never silent

    title = (info.title or "").strip()
    artist = (info.artist or "").strip()
    album = (info.album_title or "").strip()

    return {
        "available": True,
        "playing": playing,
        "status": status,
        "source": s.source_app_user_model_id or "",
        "is_spotify": _PREFERRED in (s.source_app_user_model_id or "").lower(),
        "track": {
            "title": title, "artist": artist, "album": album,
            "position": pos, "duration": dur,
            # Identity of the artwork: lets the client cache the image and lets
            # us skip re-extracting the palette while the same song plays.
            "key": f"{title}|{artist}|{album}",
        },
    }


async def _thumbnail_bytes():
    s = await _session()
    if s is None:
        return None
    info = await s.try_get_media_properties_async()
    ref = info.thumbnail
    if ref is None:
        return None
    stream = await ref.open_read_async()
    size = stream.size
    if not size:
        return None
    reader = DataReader(stream)
    await reader.load_async(size)
    buf = bytearray(size)
    reader.read_bytes(buf)
    return bytes(buf)


async def _control(action):
    s = await _session()
    if s is None:
        return False
    fn = {
        "playpause": s.try_toggle_play_pause_async,
        "play":      s.try_play_async,
        "pause":     s.try_pause_async,
        "next":      s.try_skip_next_async,
        "prev":      s.try_skip_previous_async,
    }.get(action)
    if fn is None:
        return False
    return bool(await fn())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def snapshot():
    if not _AVAILABLE:
        return {"available": False, "playing": False, "track": None}
    return _run(_snapshot()) or {"available": True, "playing": False, "track": None}


def artwork():
    return _run(_thumbnail_bytes(), timeout=6.0)


def control(action):
    return bool(_run(_control(action)))


# ---------------------------------------------------------------------------
# Cover art -> accent palette
# ---------------------------------------------------------------------------
# Must track --surface in static/style.css: the accent is clamped against the
# surface it will actually be drawn on, so a theme change here is not cosmetic.
SURFACE = (0x0A, 0x0A, 0x0A)       # --surface, what the accent sits on
MIN_CONTRAST = 4.5                 # accent is used for text, so hold AA


def _lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(rgb):
    r, g, b = (_lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b=SURFACE):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def _dominant(img, boxes=10):
    """Most vibrant colour in the artwork.

    Scored by saturation x coverage rather than raw frequency: album art is
    often mostly dark background, and the eye reads the *saturated* part as the
    cover's colour.
    """
    small = img.convert("RGB").resize((80, 80))
    pal = small.quantize(colors=boxes, method=2)          # 2 = median cut
    counts = sorted(pal.getcolors(), reverse=True)        # [(count, index), ...]
    raw = pal.getpalette()
    total = sum(c for c, _ in counts) or 1

    best, best_score = None, -1.0
    for count, idx in counts:
        rgb = tuple(raw[idx * 3: idx * 3 + 3])
        h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
        coverage = count / total
        # Ignore near-black/near-white: they carry no hue to theme with.
        if l < 0.08 or l > 0.95:
            continue
        score = (s ** 1.4) * (coverage ** 0.45) * (1 - abs(l - 0.55))
        if score > best_score:
            best, best_score = rgb, score
    return best                                          # None if nothing usable


def _harmonic_partner(rgb):
    """A second ember colour that complements the accent without fighting it.

    A raw 180-degree complement at full saturation reads as a clash — two
    colours shouting at equal volume. Instead the hue is rotated to a *split*
    complement (160 degrees), which keeps the opposition but avoids the exact
    vibrating pair, and its saturation is pulled back so it plays a supporting
    role. Lightness is matched so both colours look like the same fire.
    """
    h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    h2 = (h + 160 / 360.0) % 1.0
    s2 = max(0.35, min(0.85, s * 0.78))
    l2 = min(0.72, max(0.42, l * 1.02))
    return tuple(c * 255 for c in colorsys.hls_to_rgb(h2, l2, s2))


def _visible(rgb, floor=3.0):
    """Lift a decorative colour until it reads against black."""
    h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    for _ in range(50):
        cand = tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, s))
        if contrast(cand, (0, 0, 0)) >= floor:
            return cand
        l = min(0.9, l + 0.02)
    return tuple(c * 255 for c in colorsys.hls_to_rgb(h, 0.75, s))


def _fit_contrast(rgb):
    """Lift a colour until it is legible on the near-black surface.

    Album art routinely yields deep navies and maroons; used raw they would be
    unreadable as an accent. Lightness is raised (and a floor put under
    saturation) until the pair clears MIN_CONTRAST.
    """
    h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    s = max(s, 0.45)                                    # keep it a colour, not a grey
    for _ in range(60):
        cand = tuple(c * 255 for c in colorsys.hls_to_rgb(h, l, s))
        if contrast(cand) >= MIN_CONTRAST:
            return cand
        l = min(0.95, l + 0.02)
    return tuple(c * 255 for c in colorsys.hls_to_rgb(h, 0.82, s))


def palette_for(image_bytes):
    """Full accent palette derived from cover art, or None if it can't be read."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes))
        base = _dominant(img)
        if base is None:
            return None
        # A genuinely monochrome sleeve has no hue to borrow. Boosting whatever
        # chroma JPEG noise left behind invents an arbitrary colour (a grey
        # cover came out pink), so decline and let the UI keep its own accent.
        if colorsys.rgb_to_hls(*[c / 255 for c in base])[2] < 0.12:
            return None
        accent = _fit_contrast(base)
        h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in accent])

        lighter = colorsys.hls_to_rgb(h, min(0.92, l + 0.12), s)
        dimmer = colorsys.hls_to_rgb(h, max(0.22, l - 0.22), s)
        r, g, b = (int(round(c)) for c in accent)

        # Text sitting *on* the accent: pick whichever of near-black / near-white
        # actually contrasts, rather than assuming dark.
        dark_on = contrast(accent, (10, 10, 10))
        light_on = contrast(accent, (240, 240, 240))
        on_accent = "#0A0A0A" if dark_on >= light_on else "#F0F0F0"

        # Embers burn in two colours: the accent, and a harmonised partner.
        ember_a = _visible(accent)
        ember_b = _visible(_harmonic_partner(accent))
        ar, ag, ab = (int(round(c)) for c in ember_a)
        br, bg_, bb = (int(round(c)) for c in ember_b)

        # Haze is not the accent at low opacity — that reads as a clean coloured
        # wash. Smoke lit from within is a *dark, desaturated* version of the
        # hue at fairly high alpha, so it stays close to black while still
        # carrying colour. Same hue, much lower lightness.
        def _smoke(rgb, light, sat, alpha):
            hh, _, ss = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
            r_, g_, b_ = colorsys.hls_to_rgb(hh, light, min(ss, sat))
            return (f"rgba({int(r_ * 255)}, {int(g_ * 255)}, {int(b_ * 255)}, {alpha})")

        haze_1 = _smoke(accent, 0.20, 0.62, 0.55)
        haze_2 = _smoke(ember_b, 0.15, 0.55, 0.42)

        # Incandescent core. A real ember is hottest at its centre, where it
        # glows nearly white, and only shows its colour at the cooling edge.
        # Reproducing that is what makes a mote read as *burning* rather than as
        # a coloured dot — and it works for any album hue, so the fire still
        # looks like fire when Spotify serves a cold cover.
        def _hot(rgb, light=0.88, sat=0.55):
            hh, _, ss = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
            return tuple(c * 255 for c in colorsys.hls_to_rgb(hh, light, min(ss, sat)))

        core_a = _hot(ember_a)
        core_b = _hot(ember_b)

        return {
            "accent":     _hex(accent),
            "accent2":    _hex([c * 255 for c in lighter]),
            "accentDim":  _hex([c * 255 for c in dimmer]),
            "onAccent":   on_accent,
            "soft":       f"rgba({r}, {g}, {b}, 0.10)",
            "line":       f"rgba({r}, {g}, {b}, 0.24)",
            "glowStrong": f"rgba({r}, {g}, {b}, 0.28)",
            "wash1":      f"rgba({r}, {g}, {b}, 0.055)",
            "wash2":      f"rgba({r}, {g}, {b}, 0.035)",
            # ember palette
            "emberA":     _hex(ember_a),
            "emberB":     _hex(ember_b),
            "coreA":      _hex(core_a),
            "coreB":      _hex(core_b),
            "haze1":      haze_1,
            "haze2":      haze_2,
            "contrast":   round(contrast(accent), 2),
        }
    except Exception as e:
        _log.debug("palette extraction failed: %s", e)
        return None
