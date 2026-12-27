"""Watch declared project roots for file writes, so the tracker can learn the
real path of what is being worked on instead of guessing from a window title.

The filter (is_interesting) is pure; the Watcher class below runs one daemon
thread per declared root and remembers the most recent interesting write.
"""
import os
import re
import stat

# Whole path segments that mean "generated, not authored". Matched case-folded
# against each segment, never as a substring: a project called "Saved Game" is
# authored work and must survive.
IGNORED_SEGMENTS = {
    ".git", ".hg", ".svn", ".vs", ".idea", ".gradle",
    "__pycache__", "node_modules", "venv", ".venv", "env",
    "saved", "intermediate", "deriveddatacache", "binaries", "build",
    "bin", "dist", ".next", ".cache", "logs",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".superpowers",
    "site-packages", ".expo",
    # Running programs' caches and scratch space (such as a server's
    # database\http_cache), never authored work.
    "cache", "caches", "http_cache", "tmp", "temp",
}

# Extensions that are never the thing you were working on.
IGNORED_SUFFIXES = (
    ".tmp", ".temp", ".lock", ".bak", ".log", ".pyc", ".pyo",
    ".blend1", ".blend2", ".blend3", ".autosave", ".asv",
    ".crdownload", ".part", ".partial", ".swp", ".swo", ".ldb", ".db-journal",
    # The tracker's own database lives inside a watched root (config.DATA_DIR
    # inside a project folder), so its continuous writes must never count as work.
    ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3",
)

# Filename prefixes used by editors and Office for lock / scratch files.
IGNORED_PREFIXES = ("~$", "~", ".#", ".~lock.")

# Atomic-write scratch names: an editor or agent writes
# "design.md.tmp.30928.d174bc00854c" and renames it over the real file, and
# `sed -i` writes "sedAb12Cd" beside it. The rename's target is the real save.
ATOMIC_TEMP_MARKER = ".tmp."
_SED_TEMP_RE = re.compile(r"^sed[A-Za-z0-9]{6}$")


def _is_log_name(name):
    """True if this file name is a log, whatever its extension.

    Running programs inside a root write logs under any extension, as
    a trading bot's eod_log.txt would. The case-folded stem (name minus its last
    extension) must be `log` or end in `_log`, `-log` or `.log`; words that
    merely end in "log" (CHANGELOG, blog, catalog) are authored files.
    """
    stem = os.path.splitext(str(name))[0].lower()
    return stem == "log" or stem.endswith(("_log", "-log", ".log"))


def is_interesting(path):
    """True if this write plausibly represents work the user did."""
    if not path:
        return False
    norm = str(path).replace("/", os.sep)
    name = os.path.basename(norm)
    if not name:
        return False

    low = name.lower()
    if low.endswith(IGNORED_SUFFIXES):
        return False
    if _is_log_name(name):
        return False
    if any(name.startswith(p) for p in IGNORED_PREFIXES):
        return False
    if ATOMIC_TEMP_MARKER in low or _SED_TEMP_RE.match(name):
        return False

    head = os.path.dirname(norm)
    for seg in head.split(os.sep):
        if seg.lower() in IGNORED_SEGMENTS:
            return False
    return True


import ctypes
import logging
import threading
import time as _time
from ctypes import wintypes

import win32con
import win32file

import config
import settings
from applog import get_logger

_log = get_logger("watcher")

# A write is only attributed if it lands inside the session that was open at
# the time, so the watcher only ever needs the most recent one. Keeping a
# single slot rather than a queue means there is no buffer to grow or drain.
_FILE_LIST_DIRECTORY = 0x0001

_NOTIFY = (win32con.FILE_NOTIFY_CHANGE_FILE_NAME
           | win32con.FILE_NOTIFY_CHANGE_LAST_WRITE)

# Writes to the same path closer together than this are one edit, not several.
DEBOUNCE = 2.0

# Total time start() waits for the watch handles to open.
READY_TIMEOUT = 2.0

# Upper bound on remembered paths in the debounce table.
_RECENT_MAX = 512

# A write is stamped with the file's own mtime, clamped to [now - MTIME_SLACK,
# now]. The floor stops a copied/restored file with a preserved old mtime from
# being stamped hours in the past (it would silently match no session window);
# the ceiling stops a future mtime or clock skew from poisoning every later
# window. Seconds.
MTIME_SLACK = 60

INSTANCE = None

# win32file has no CancelIoEx, and CloseHandle() on a directory handle blocks
# for as long as another thread sits inside a synchronous
# ReadDirectoryChangesW on it - so stop() cannot simply close the handle.
# CancelIoEx aborts that pending call from outside; the watching thread then
# closes its own handle on the way out.
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_kernel32.CancelIoEx.restype = wintypes.BOOL


def _norm(p):
    """Comparable form of a path: absolute, normalised, case-folded."""
    return os.path.normcase(os.path.normpath(os.path.abspath(str(p))))


def _is_under(path, base):
    """True if `path` is `base` or lies beneath it.

    The separator boundary matters: a sibling called "datafiles" is not under
    "data".
    """
    return path == base or path.startswith(base + os.sep)


class _RootThread(threading.Thread):
    """Blocking ReadDirectoryChangesW over one root subtree.

    Attribute names are deliberately not `_handle`/`_stopping`: threading.Thread
    keeps its own private `_handle` on Python 3.13+, and shadowing it breaks
    is_alive()/join().
    """

    def __init__(self, root, on_write, retry=False):
        super().__init__(daemon=True, name=f"watch:{os.path.basename(root)}")
        self.root = root
        self._on_write = on_write
        self._retry = retry                 # opening it has failed before
        self.failed = False                 # the folder could not be opened
        self._dir_handle = None
        self._dir_lock = threading.Lock()   # guards _dir_handle
        self._stop_requested = threading.Event()
        # Set once the directory handle is open (or has definitively failed),
        # so start() can return only when the watch is live.
        self.ready = threading.Event()

    def run(self):
        try:
            handle = win32file.CreateFile(
                self.root, _FILE_LIST_DIRECTORY,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE
                | win32con.FILE_SHARE_DELETE,
                None, win32con.OPEN_EXISTING,
                win32con.FILE_FLAG_BACKUP_SEMANTICS, None)
            with self._dir_lock:
                self._dir_handle = handle
        except Exception as e:
            # check() tries again every 30 s; one warning is enough.
            _log.log(logging.DEBUG if self._retry else logging.WARNING,
                     "cannot watch %s: %s", self.root, e)
            self.failed = True
            self.ready.set()            # never leave a waiter blocked on a dead root
            return

        try:
            _log.info("watching %s", self.root)
            self.ready.set()
            while not self._stop_requested.is_set():
                try:
                    results = win32file.ReadDirectoryChangesW(
                        handle, 65536, True, _NOTIFY, None, None)
                except Exception as e:
                    # Raised when stop() cancels the pending read (expected),
                    # and on genuine errors (worth a log line: this root is
                    # now unwatched until check() can open it again).
                    if not self._stop_requested.is_set():
                        _log.warning("watch on %s ended: %s", self.root, e)
                    break
                # An overflowed buffer comes back empty: events were dropped,
                # but the thread must keep watching rather than die.
                for _action, rel in results or []:
                    try:
                        self._on_write(os.path.join(self.root, rel))
                    except Exception:
                        _log.exception("watcher callback failed")
        finally:
            self._close()               # never leak the handle, whatever happened

    def _close(self):
        with self._dir_lock:
            h, self._dir_handle = self._dir_handle, None
            if h:
                try:
                    win32file.CloseHandle(h)
                except Exception:
                    pass

    def _cancel(self):
        """Abort a ReadDirectoryChangesW pending on this root's handle."""
        with self._dir_lock:
            h = self._dir_handle
            if h:
                try:
                    _kernel32.CancelIoEx(int(h), None)
                except Exception:
                    pass

    def stop(self, timeout=2.0):
        """Ask the thread to finish and wait for it; safe to call repeatedly.

        The cancel is retried because stop() can land in the gap between the
        loop's stop check and the thread entering ReadDirectoryChangesW, in
        which case the first cancel finds nothing to abort.
        """
        self._stop_requested.set()
        deadline = _time.time() + timeout
        while self.is_alive() and _time.time() < deadline:
            self._cancel()
            self.join(0.05)
        if self.is_alive():
            _log.warning("watch thread for %s did not stop", self.root)


class Watcher:
    """Remembers the most recent interesting write across all roots."""

    def __init__(self, roots=None):
        from projects import active_roots
        self.roots = active_roots(roots)
        # Folders whose writes are never work: the app's own output (which can
        # sit inside a project folder) is checked separately in _is_own_output.
        self._ignored = [_norm(f) for f in settings.get("ignored_folders")]
        self._threads = []
        self._lock = threading.Lock()
        self._last = None               # (ts, path)
        self._recent = {}               # path -> ts, for debouncing

    def _is_own_output(self, path):
        # The app's own output lives inside a watched root: config.DATA_DIR
        # sits inside a project folder, and the evening report (data/reports/*.md) and
        # backups are written there. Without this skip the tracker would
        # attribute a project to its own report-writing every day. Anything
        # in an ignored folder is likewise never a candidate.
        target = _norm(path)
        for base in (_norm(config.DATA_DIR), *self._ignored):
            if _is_under(target, base):
                return True
        return False

    def _below_root(self, path):
        """The part of `path` under the longest root that contains it.

        Folders above a root must never veto a write: a root that itself sits
        under e.g. AppData/Local/Temp would otherwise be filtered whole. With no
        matching root the full path is returned unchanged.
        """
        target = _norm(path)
        best = None
        for r in self.roots:
            n = _norm(r)
            if _is_under(target, n) and (best is None or len(n) > len(best)):
                best = n
        if best is None:
            return path
        # normcase keeps length, so the offset is valid in the original casing.
        original = os.path.normpath(os.path.abspath(str(path)))
        return original[len(best):].lstrip(os.sep) or os.path.basename(original)

    def _record(self, path):
        if self._is_own_output(path):
            return
        if not is_interesting(self._below_root(path)):
            return
        # Require a path that currently exists as a file. A negative
        # os.path.isdir() check is not enough: is_interesting only inspects
        # parent segments, so an event on a directory itself (...\MyGame\Saved)
        # passes it, and isdir() is False once that directory has been removed
        # or renamed away. A positive isfile() check rejects directories,
        # deletions and rename-away events alike. Checked last: it costs a stat.
        try:
            st = os.stat(path)
        except OSError:
            return                      # gone (or unreadable): nothing to record
        if not stat.S_ISREG(st.st_mode):
            return
        # Stamp the WRITE, not the moment we noticed it. Delivery plus the stat
        # above can land after the saving app has lost focus (Ctrl+S, Alt+Tab),
        # and the slot is never cleared, so a delivery-time stamp would be
        # attributed to the NEXT app's session. Everything below uses this one
        # clamped timestamp; do not mix in the raw clock.
        wall = _time.time()
        now = min(max(st.st_mtime, wall - MTIME_SLACK), wall)
        with self._lock:
            prev = self._recent.get(path)
            if prev is not None and now - prev < DEBOUNCE:
                # Deliberately do NOT refresh _recent[path] here. The window is
                # a fixed bucket from the last *recorded* write; refreshing it
                # would let a steady autosave cadence (Blender, Unreal: every
                # second or so) suppress itself forever, so the file would be
                # recorded once and never again.
                return
            self._recent[path] = now
            if len(self._recent) > _RECENT_MAX:
                # Bound the debounce table: drop entries older than a minute,
                # then, if a burst of distinct paths still leaves it too big,
                # keep only the most recent _RECENT_MAX.
                cutoff = now - 60
                kept = [(k, v) for k, v in self._recent.items() if v > cutoff]
                if len(kept) > _RECENT_MAX:
                    kept.sort(key=lambda kv: kv[1], reverse=True)
                    kept = kept[:_RECENT_MAX]
                self._recent = dict(kept)
            # mtime is not monotonic across events: a copy or restore carries
            # an old mtime. Without this guard a stale file would displace a
            # fresh save and the real write would fall out of its window.
            # (_recent above is per-path and must still see every event.)
            if self._last is None or now >= self._last[0]:
                self._last = (now, path)

    def start(self):
        self._open(self.roots)
        return self

    def _open(self, roots, failed=()):
        new = []
        for r in roots:
            t = _RootThread(r, self._record, retry=r in failed)
            t.start()
            self._threads.append(t)
            new.append(t)
        # Return only once every watch is live, so a caller (or a test) that
        # writes a file right after start() cannot beat the watch and lose the
        # event for good. Bounded and non-fatal: a slow root must never keep the
        # app from starting.
        deadline = _time.monotonic() + READY_TIMEOUT
        for t in new:
            if not t.ready.wait(max(0.0, deadline - _time.monotonic())):
                _log.warning("watch on %s not ready after %.1fs", t.root, READY_TIMEOUT)

    def recheck(self):
        """Watch any project folder that is available but not being watched,
        such as one on a drive connected after the app started. Folders that
        are being watched are left alone."""
        from projects import active_roots
        alive = [t for t in self._threads if t.is_alive()]
        never_opened = {t.root for t in self._threads if t not in alive and t.failed}
        self._threads = alive
        watched = {t.root for t in alive}
        self.roots = active_roots()
        self._open([r for r in self.roots if r not in watched], never_opened)

    def stop(self):
        threads, self._threads = self._threads, []
        for t in threads:
            t.stop()

    def latest_between(self, start_ts, end_ts):
        """The newest interesting path written in [start_ts, end_ts], else None.

        Single-slot contract: only the most recent write is kept, and reading
        it is non-destructive (it is never cleared). The caller must therefore
        pass a session's own start and end timestamps; two overlapping windows
        will both be given the same write. That is correct because sessions
        are sequential and do not overlap.
        """
        with self._lock:
            if not self._last:
                return None
            ts, path = self._last
        return path if start_ts <= ts <= end_ts else None


def start_watching(roots=None):
    """Start the shared watcher and return it, or None if it could not start.

    Safe to call when no root is usable (an idle Watcher is returned). Never
    raises: a watcher failure must not break tracking. On failure any
    partially-started threads are stopped and INSTANCE is left as None.
    """
    global INSTANCE
    w = None
    try:
        w = Watcher(roots)
        w.start()
    except Exception:
        _log.exception("could not start the file watcher")
        if w is not None:
            try:
                w.stop()
            except Exception:
                _log.exception("could not stop a partially-started watcher")
        INSTANCE = None
        return None
    INSTANCE = w
    return w


_restart_lock = threading.Lock()


def restart(_value=None):
    """Watch the currently saved folders instead of the previous ones. Returns
    False if that failed, in which case tracking goes on from window titles."""
    with _restart_lock:
        old = INSTANCE
        started = start_watching()
        if old is not None:
            old.stop()
        return started is not None


def check():
    """Called every 30 seconds by the scheduler: see Watcher.recheck. Never
    raises."""
    with _restart_lock:
        try:
            if INSTANCE is None:
                start_watching()
            else:
                INSTANCE.recheck()
        except Exception:
            _log.exception("could not check the watched folders")


def follow_settings():
    """Start watching the saved folders and keep following changes to them."""
    settings.subscribe("project_roots", restart)
    settings.subscribe("ignored_folders", restart)
    return start_watching()


def latest_between(start_ts, end_ts):
    """Module-level accessor the tracker uses; never raises."""
    try:
        return INSTANCE.latest_between(start_ts, end_ts) if INSTANCE else None
    except Exception:
        return None
