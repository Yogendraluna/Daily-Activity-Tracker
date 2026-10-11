"""Watch declared project roots for file writes, so the tracker can learn the
real path of what is being worked on instead of guessing from a window title.

The filter (is_interesting) is pure; the Watcher class below runs one daemon
thread per declared root and remembers the most recent interesting write.
"""
import os

# Whole path segments that mean "generated, not authored". Matched case-folded
# against each segment, never as a substring: a project called "Saved Game" is
# authored work and must survive.
IGNORED_SEGMENTS = {
    ".git", ".hg", ".svn", ".vs", ".idea", ".gradle",
    "__pycache__", "node_modules", "venv", ".venv", "env",
    "saved", "intermediate", "deriveddatacache", "binaries", "build", "obj",
    "bin", "dist", ".next", ".cache", "logs",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".superpowers",
    "site-packages", ".expo",
}

# Extensions that are never the thing you were working on.
IGNORED_SUFFIXES = (
    ".tmp", ".temp", ".lock", ".bak", ".log", ".pyc", ".pyo",
    ".blend1", ".blend2", ".blend3", ".autosave", ".asv",
    ".crdownload", ".part", ".partial", ".swp", ".swo", ".ldb", ".db-journal",
    # The tracker's own database lives inside a watched root (config.DATA_DIR
    # under D:\Script), so its continuous writes must never count as work.
    ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3",
)

# Filename prefixes used by editors and Office for lock / scratch files.
IGNORED_PREFIXES = ("~$", "~", ".#", ".~lock.")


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
    if any(name.startswith(p) for p in IGNORED_PREFIXES):
        return False

    head = os.path.dirname(norm)
    for seg in head.split(os.sep):
        if seg.lower() in IGNORED_SEGMENTS:
            return False
    return True


import ctypes
import threading
import time as _time
from ctypes import wintypes

import win32con
import win32file

import config
from applog import get_logger

_log = get_logger("watcher")

# A write is only attributed if it lands inside the session that was open at
# the time, so the watcher only ever needs the most recent one. Keeping a
# single slot rather than a queue means there is no buffer to grow or drain.
_FILE_LIST_DIRECTORY = 0x0001

_NOTIFY = (win32con.FILE_NOTIFY_CHANGE_FILE_NAME
           | win32con.FILE_NOTIFY_CHANGE_DIR_NAME
           | win32con.FILE_NOTIFY_CHANGE_LAST_WRITE)

# Writes to the same path closer together than this are one edit, not several.
DEBOUNCE = 2.0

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

    def __init__(self, root, on_write):
        super().__init__(daemon=True, name=f"watch:{os.path.basename(root)}")
        self.root = root
        self._on_write = on_write
        self._dir_handle = None
        self._dir_lock = threading.Lock()   # guards _handle
        self._stop_requested = threading.Event()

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
            _log.warning("cannot watch %s: %s", self.root, e)
            return

        _log.info("watching %s", self.root)
        try:
            while not self._stop_requested.is_set():
                try:
                    results = win32file.ReadDirectoryChangesW(
                        handle, 65536, True, _NOTIFY, None, None)
                except Exception as e:
                    # Raised when stop() cancels the pending read (expected),
                    # and on genuine errors (worth a log line: this root is
                    # now unwatched until the app restarts).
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
        self._threads = []
        self._lock = threading.Lock()
        self._last = None               # (ts, path)
        self._recent = {}               # path -> ts, for debouncing

    @staticmethod
    def _is_own_output(path):
        # The app's own output lives inside a watched root: config.DATA_DIR
        # sits under D:\Script, and the evening report (data/reports/*.md) and
        # backups are written there. Without this skip the tracker would
        # attribute a project to its own report-writing every day. Anything
        # under NEVER_WATCH is likewise never a candidate.
        target = _norm(path)
        for base in (config.DATA_DIR, *config.NEVER_WATCH):
            if _is_under(target, _norm(base)):
                return True
        return False

    def _record(self, path):
        if self._is_own_output(path):
            return
        if not is_interesting(path):
            return
        # is_interesting only inspects parent segments, so a change event on a
        # directory itself (e.g. ...\MyGame\Saved) would pass. Checked last
        # because it costs a stat.
        if os.path.isdir(path):
            return
        now = _time.time()
        with self._lock:
            prev = self._recent.get(path)
            if prev is not None and now - prev < DEBOUNCE:
                self._recent[path] = now
                return
            self._recent[path] = now
            if len(self._recent) > 512:          # bound the debounce table
                cutoff = now - 60
                self._recent = {k: v for k, v in self._recent.items() if v > cutoff}
            self._last = (now, path)

    def start(self):
        for r in self.roots:
            t = _RootThread(r, self._record)
            t.start()
            self._threads.append(t)
        return self

    def stop(self):
        threads, self._threads = self._threads, []
        for t in threads:
            t.stop()

    def latest_between(self, start_ts, end_ts):
        """The newest interesting path written in [start_ts, end_ts], else None."""
        with self._lock:
            if not self._last:
                return None
            ts, path = self._last
        return path if start_ts <= ts <= end_ts else None


def start_watching(roots=None):
    """Start the shared watcher. Safe to call when no root is usable."""
    global INSTANCE
    INSTANCE = Watcher(roots).start()
    return INSTANCE


def latest_between(start_ts, end_ts):
    """Module-level accessor the tracker uses; never raises."""
    try:
        return INSTANCE.latest_between(start_ts, end_ts) if INSTANCE else None
    except Exception:
        return None
