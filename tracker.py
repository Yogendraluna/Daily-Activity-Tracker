"""Background foreground-window tracker (Windows).

Precision features:
  * Event-driven focus tracking (SetWinEventHook) — switches are captured the
    instant they happen, not on the next poll. A short poll still runs to catch
    in-window title changes (tab / file switches) and idle.
  * Browser URL capture (via browser_url / UI Automation) — the exact site is
    recorded instead of just the tab title.
  * Precise "away" detection — a locked workstation counts as away immediately,
    and long idle is capped (see config.IDLE_BREAK_CAP).
Every native call is best-effort: a failure degrades gracefully to polling.
"""
import ctypes
import ctypes.wintypes as wintypes
import sys
import threading
import time as _time
import traceback
from datetime import datetime

import psutil
import win32gui
import win32process

from applog import get_logger
from config import (CARRY_EXPIRY, HEARTBEAT_INTERVAL, IDLE_BREAK_CAP,
                    POLL_INTERVAL, RESEARCH_CHAIN_BREAK, RESEARCH_LINK_WINDOW,
                    TRACKER_STALL_AFTER)
from classifier import classify, BROWSER_EXES, AUTHORING_CATEGORIES
from database import add_activity
import browser_url
import projects
import research
import settings
import watcher

_log = get_logger()
_classify_warned = False        # page classification failure is logged once


def _idle_seconds():
    """Seconds since the last keyboard/mouse input."""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    millis = ctypes.windll.kernel32.GetTickCount() - info.dwTime
    return millis / 1000.0


_desktop_warned = False


def _is_locked():
    """True when the workstation is locked (input is on the secure desktop).

    `OpenInputDesktop` fails for reasons that are *not* a lock — most notably an
    RDP session, where the input desktop belongs to a different session. Reading
    that failure as "locked" is expensive: the tracker then records nothing at
    all, not even idle, for as long as the condition lasts. So an ambiguous
    failure is reported as *unlocked* and left to idle detection, which already
    handles genuine absence (a locked machine produces no input, so it becomes
    idle and then dormant within IDLE_BREAK_CAP).
    """
    global _desktop_warned
    try:
        user32 = ctypes.windll.user32
        MAXIMUM_ALLOWED = 0x02000000
        hdesk = user32.OpenInputDesktop(0, False, MAXIMUM_ALLOWED)
        if not hdesk:
            err = ctypes.GetLastError()
            if not _desktop_warned:
                _desktop_warned = True
                _log.warning(
                    "OpenInputDesktop failed (WinError %s) - cannot read lock "
                    "state, likely a remote/disconnected session. Treating as "
                    "unlocked and relying on idle detection.", err)
            return False
        if _desktop_warned:
            _desktop_warned = False
            _log.info("OpenInputDesktop working again - lock state readable")
        UOI_NAME = 2
        buf = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        ok = user32.GetUserObjectInformationW(
            hdesk, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(needed))
        user32.CloseDesktop(hdesk)
        if not ok:
            return False
        return buf.value != "Default"       # "Winlogon"/"Screen-saver" => away
    except Exception:
        return False


def _foreground():
    """Return (exe_name, window_title, hwnd, exe_path) of the focused window."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None, None, None, None
        title = win32gui.GetWindowText(hwnd) or ""
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        exe, exe_path = "", None
        if pid:
            try:
                p = psutil.Process(pid)
                exe = p.name()
                try:
                    exe_path = p.exe()
                except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                    exe_path = None          # protected process; name is enough
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                exe = ""
        return exe, title, hwnd, exe_path
    except Exception:
        return None, None, None, None


# --- event-driven foreground hook ------------------------------------------
_EVENT_SYSTEM_FOREGROUND = 0x0003
_WINEVENT_OUTOFCONTEXT = 0x0000
_WINEVENT_SKIPOWNPROCESS = 0x0002
_WM_QUIT = 0x0012
_WinEventProc = ctypes.WINFUNCTYPE(
    None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
    wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)


class ForegroundHook(threading.Thread):
    """Calls `on_change` the instant the foreground window changes. Runs its own
    message pump. Degrades silently — if it can't install, the tracker's poll
    still works, just a little less instantly."""

    def __init__(self, on_change):
        super().__init__(daemon=True)
        self._on_change = on_change
        self._tid = None
        self._hook = None
        self._cb = None

    def run(self):
        try:
            import win32api
            user32 = ctypes.windll.user32
            self._tid = win32api.GetCurrentThreadId()
            self._cb = _WinEventProc(self._handler)      # keep a live reference
            self._hook = user32.SetWinEventHook(
                _EVENT_SYSTEM_FOREGROUND, _EVENT_SYSTEM_FOREGROUND, 0,
                self._cb, 0, 0, _WINEVENT_OUTOFCONTEXT | _WINEVENT_SKIPOWNPROCESS)
            if not self._hook:
                print("[tracker] focus hook: SetWinEventHook returned 0")
                return
            win32gui.PumpMessages()                      # blocks until WM_QUIT
        except Exception as e:
            print(f"[tracker] focus hook unavailable ({e}); polling only")
        finally:
            try:
                if self._hook:
                    ctypes.windll.user32.UnhookWinEvent(self._hook)
            except Exception:
                pass

    def _handler(self, hHook, event, hwnd, idObj, idChild, thread, ts):
        try:
            self._on_change()
        except Exception:
            pass

    def stop(self):
        if self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, _WM_QUIT, 0, 0)
            except Exception:
                pass


def _stack_of(thread):
    """The current stack of a live thread, as text."""
    frame = sys._current_frames().get(thread.ident)
    if frame is None:
        return "<thread has no frame>"
    return "".join(traceback.format_stack(frame))


class _Watchdog(threading.Thread):
    """Notices when the tracker loop stops ticking.

    A hung native call freezes `Tracker.run()` without raising, and that failure
    is invisible from outside: the process stays up, the scheduler keeps firing
    reports on time, and only the activity table goes quiet. This makes the stall
    loud, and dumps the tracker's stack so the hang site is known rather than
    guessed. It deliberately does not try to kill the thread — a hung thread
    cannot be killed in Python — the guards upstream are what prevent the hang.
    """

    CHECK_INTERVAL = 30.0

    def __init__(self, tracker):
        super().__init__(daemon=True, name="tracker-watchdog")
        self._tracker = tracker
        self._stop = threading.Event()
        self._reported = False

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.wait(self.CHECK_INTERVAL):
            t = self._tracker
            if t.paused or not t.is_alive():
                continue
            silent = _time.time() - t.last_tick
            if silent < TRACKER_STALL_AFTER:
                if self._reported:
                    self._reported = False
                    _log.info("tracker loop resumed after a stall")
                continue
            if self._reported:
                continue                    # one report per stall, not per check
            self._reported = True
            _log.error(
                "STALLED: tracker loop has not completed a tick in %.0fs "
                "(poll interval %ss) - activity is no longer being recorded",
                silent, POLL_INTERVAL)
            _log.error("tracker thread stack at stall:\n%s", _stack_of(t))


# Set to the running Tracker so other modules can read the in-progress session.
INSTANCE = None


def live_session():
    """The current, not-yet-written session as a dict (or None)."""
    return INSTANCE.snapshot_open() if INSTANCE else None


class Tracker(threading.Thread):
    """Samples the foreground window and writes coalesced activity sessions."""

    def __init__(self):
        super().__init__(daemon=True)
        self._stop = threading.Event()
        self._wake = threading.Event()      # set by the focus hook / stop()
        self.paused = False
        self.ignore_hours = False           # Test tool: track regardless of hours
        self._cur = None                    # current open session or None
        self._dormant = False               # True while "away" (idle-capped/locked)
        self._hook = None
        self._watchdog = None
        self.last_tick = _time.time()       # read by the watchdog
        self._written = 0                   # sessions written since start
        # The last path-derived attribution, reused across title-only session
        # splits: (app, project, path), or None. A session is keyed on its
        # window title, so an app that reports its editor area as the title
        # (Blender, Unreal) is split into many short sessions of which only
        # one contains the actual write.
        self._carry = None
        # End time of the last session that wrote a file or used the carry.
        # The carry expires CARRY_EXPIRY seconds after it.
        self._carry_end = None
        # (project, end_ts) of the last folder-verified file-creating session,
        # or of a linked research session that extended it. Research that
        # starts within RESEARCH_LINK_WINDOW of end_ts is credited to project.
        self._anchor = None
        self._last_beat = _time.time()
        global INSTANCE
        INSTANCE = self

    def snapshot_open(self):
        c = self._cur
        if not c:
            return None
        return {
            "app": c["app"], "title": c["title"], "category": c["category"],
            "project": c["project"], "is_idle": c["is_idle"], "url": c.get("url"),
            "topic": c.get("topic"),
            "start_ts": c["start"], "elapsed": max(0.0, _time.time() - c["start"]),
        }

    # -- session helpers ----------------------------------------------------
    def _open(self, app, title, category, project, is_idle, url=None,
              topic=None):
        self._cur = {
            "day": datetime.now().strftime("%Y-%m-%d"),
            "app": app, "title": title, "category": category,
            "project": project, "start": _time.time(), "is_idle": is_idle,
            "url": url, "topic": topic,
        }

    def _resolve_research(self, c, end_ts):
        """(project, source, topic) for a Research or YouTube Channel session.

        Research is credited to the project the user was working on when they
        left a folder-verified one within RESEARCH_LINK_WINDOW; otherwise it
        is stored as "learning" with its topic and no project.
        """
        if c["category"] == "YouTube Channel":
            return "YouTube channel", "channel", None
        topic = c.get("topic")
        if (self._anchor is not None
                and c["start"] - self._anchor[1] <= RESEARCH_LINK_WINDOW):
            return self._anchor[0], "research", topic
        return None, "learning", topic

    def _update_anchor(self, c, end_ts, project, source):
        """Move the research anchor after a session has been attributed."""
        category = c["category"]
        if category in AUTHORING_CATEGORIES and source in ("path", "carry"):
            self._anchor = (project, end_ts)
        elif category == "Research" and source == "research":
            self._anchor = (project, end_ts)
        elif (not c["is_idle"] and category != "Research"
              and end_ts - c["start"] >= RESEARCH_CHAIN_BREAK):
            self._anchor = None

    def _resolve_project(self, c, end_ts, roots=None):
        """(project, path, source) for a session about to be written.

        Resolved at FLUSH rather than at open: the file write usually happens
        after the app takes focus — you focus Blender, then save three minutes
        later. A write is only attributed when it lands inside this session's
        own lifetime, so a write made while another app was focused belongs to
        that session, not this one.

        Any failure here falls back to the title heuristic. An inaccurate
        project is a bad report; a raised exception is a lost one.
        """
        if c["is_idle"]:
            return None, None, None
        # Only an application that creates files can be credited with a write
        # or a carry: a browser or media player that merely had focus must not.
        if c["category"] not in AUTHORING_CATEGORIES:
            return c["project"], None, ("title" if c["project"] else None)
        try:
            hit = watcher.latest_between(c["start"], end_ts)
            if hit:
                ref = projects.resolve(hit, roots)
                if ref:
                    self._carry = (c["app"], ref.project, hit)
                    self._carry_end = end_ts
                    return ref.project, hit, "path"
        except Exception:
            _log.exception("project resolution failed; using the title guess")
        # No write in this session. Inherit the last path-derived project, but
        # only within the same application: switching to a different
        # file-creating app ends the carry. A non-authoring session (browser,
        # video, AI chat) returns above and deliberately leaves the carry
        # alone, so looking something up and returning to the same scene keeps
        # its project - the same precedent as an idle session. The carry also
        # expires once CARRY_EXPIRY (15 minutes) passes without a session of
        # that app that wrote a file or carried the project, so an evening of
        # games or video does not hand yesterday's project to whatever is
        # opened next. Each carried session refreshes it.
        # "carry" is a distinct source so the hit rate stays three honest
        # buckets - observed ("path"), inherited ("carry"), guessed ("title").
        if self._carry is not None:
            if (self._carry[0] == c["app"]
                    and c["start"] - self._carry_end <= CARRY_EXPIRY):
                self._carry_end = end_ts
                return self._carry[1], self._carry[2], "carry"
            self._carry = None
        # source is only "title" when the heuristic actually produced a project.
        return c["project"], None, ("title" if c["project"] else None)

    def _flush(self):
        c = self._cur
        self._cur = None
        if not c:
            return
        end_ts = _time.time()
        topic = None
        if c["category"] in ("Research", "YouTube Channel"):
            project, source, topic = self._resolve_research(c, end_ts)
            path = None
        else:
            project, path, source = self._resolve_project(c, end_ts)
        self._update_anchor(c, end_ts, project, source)
        add_activity(
            c["day"], c["app"], c["title"], c["category"], project,
            c["start"], end_ts, c["is_idle"], url=c.get("url"),
            path=path, source=source, topic=topic,
        )
        self._written += 1

    # -- control ------------------------------------------------------------
    def stop(self):
        self._stop.set()
        self._wake.set()
        if self._hook:
            self._hook.stop()
        if self._watchdog:
            self._watchdog.stop()

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self._flush()
        return self.paused

    def _on_foreground(self):
        self._wake.set()                    # wake the loop for instant sampling

    # -- main loop ----------------------------------------------------------
    def run(self):
        _log.info("tracker started (poll=%ss, idle=%ss, tracking from %s)",
                  POLL_INTERVAL, settings.idle_seconds(),
                  settings.get("track_from") or "midnight (all day)")
        self._hook = ForegroundHook(self._on_foreground)
        self._hook.start()
        self._watchdog = _Watchdog(self)
        self._watchdog.start()
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                # Never let one bad tick kill the loop, but never lose it either
                # — a silently swallowed error here is what makes a degraded
                # tracker impossible to diagnose after the fact.
                _log.exception("tick failed")
            self.last_tick = _time.time()
            self._heartbeat()
            self._wake.wait(POLL_INTERVAL)
            self._wake.clear()
        self._flush()
        _log.info("tracker stopped (%d sessions written this run)", self._written)

    @staticmethod
    def _classify_page(title, url, category):
        """(category, topic) for a browser page. A failure here must never
        break tracking: it keeps the plain category and is logged once."""
        global _classify_warned
        try:
            kind, topic = research.classify_page(title, url)
            if kind:
                return (research.CATEGORY_FOR_KIND[kind],
                        topic if kind == "research" else None)
        except Exception:
            if not _classify_warned:
                _classify_warned = True
                _log.exception("page classification failed; recording as %s",
                               category)
        return category, None

    def _heartbeat(self):
        """Periodic proof-of-life, so a quiet day can be told apart from a dead
        tracker without having to reconstruct it from the database afterwards."""
        now = _time.time()
        if now - self._last_beat < HEARTBEAT_INTERVAL:
            return
        self._last_beat = now
        _log.info("heartbeat: %d sessions written, paused=%s dormant=%s current=%s",
                  self._written, self.paused, self._dormant,
                  self._cur["app"] if self._cur else "-")

    def _tick(self):
        # Nothing at all is noted until the user has finished setup. Returns
        # without closing anything: once setup is done this can only be a
        # failed read of the settings, and the next tick tries again.
        if not settings.get("setup_done"):
            return

        now = datetime.now()

        if self.paused:
            self._flush()
            return

        # Only track from the start time onward (no hard end — evening work
        # counts). None means all day.
        start = settings.track_from()
        if not self.ignore_hours and start is not None and now.time() < start:
            self._flush()
            return

        # Locked workstation => away immediately (not even counted as a break).
        if _is_locked():
            if self._cur and not self._cur["is_idle"]:
                self._flush()
            self._dormant = True
            return

        # Idle => record a *capped* break; beyond the cap the user is "away".
        if _idle_seconds() >= settings.idle_seconds():
            if self._cur and not self._cur["is_idle"]:
                self._flush()
            if self._dormant:
                return
            if not (self._cur and self._cur["is_idle"]):
                self._open("(idle)", "", "Idle", None, True)
            elif _time.time() - self._cur["start"] >= IDLE_BREAK_CAP:
                self._flush()
                self._dormant = True
            return

        # Active again.
        self._dormant = False

        exe, title, hwnd, exe_path = _foreground()
        if not exe:
            return
        app, category, project = classify(exe, title, exe_path=exe_path)

        key_now = (app, title, False)
        key_cur = (
            (self._cur["app"], self._cur["title"], self._cur["is_idle"])
            if self._cur else None
        )
        day_changed = self._cur and self._cur["day"] != now.strftime("%Y-%m-%d")

        if key_cur != key_now or day_changed:
            self._flush()
            url, topic = None, None
            if exe.lower() in BROWSER_EXES:          # exact site via UI Automation
                url = browser_url.get_url_safe(hwnd)
                if url:
                    app, category, project = classify(exe, title, url,
                                                      exe_path=exe_path)
                # Every browser session is classified, URL or not: streaming
                # rows often carry no URL and only the title rule catches them.
                category, topic = self._classify_page(title, url, category)
            self._open(app, title, category, project, False, url, topic)
