"""Daily Activity Tracker — entry point.

Starts the background tracker + scheduler, serves the local dashboard, and
shows a Windows system-tray icon. Runs quietly in the background.
"""
import sys
import threading
import time
import webbrowser

import server
from applog import get_logger
from config import APP_NAME, DASHBOARD_URL
from database import backup_database, init_db
from scheduler import Scheduler
from summarizer import generate_report
from tracker import Tracker
import autostart

_log = get_logger("app")

# Held for the whole process lifetime so the OS keeps the single-instance lock.
_instance_mutex = None


def _acquire_single_instance():
    """Return True if this is the only instance. If another instance already
    holds the lock, open its dashboard and return False so we can exit — this
    prevents the duplicate tray icon / port clash when the app is launched
    twice (e.g. autostart + a manual launch)."""
    global _instance_mutex
    try:
        import win32event
        import win32api
        import winerror
        _instance_mutex = win32event.CreateMutex(None, False, "DailyActivityTracker_singleton_mutex")
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            return False
        return True
    except Exception:
        # If the check can't run, don't block startup.
        return True


def _make_icon_image(px=64):
    """The app mark: activity pulse on a rounded accent tile.

    Same geometry as static/icons/favicon.svg and the sidebar logo, so the tray,
    the browser tab and the UI all show one icon. Drawn at 4x and downsampled
    because Pillow does not antialias shapes.
    """
    from PIL import Image, ImageDraw

    S, n = 4, px * 4
    top, bot, glyph = (0x4A, 0xDE, 0x80), (0x2F, 0x9E, 0x5C), (0x0A, 0x0A, 0x0A)

    grad = Image.new("RGB", (n, n))
    gd = ImageDraw.Draw(grad)
    for i in range(n * 2):                       # diagonal accent gradient
        t = i / (n * 2 - 1)
        gd.line([(i, 0), (0, i)],
                fill=tuple(round(top[k] + (bot[k] - top[k]) * t) for k in range(3)))

    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1],
                                           radius=int(8 / 32 * n), fill=255)
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    # the #i-activity path, in the same 32-unit space as the favicon
    pts = [(x / 32 * n, y / 32 * n) for x, y in
           ((4, 16), (9.33, 16), (13.33, 5.33), (18.67, 26.67), (22.67, 16), (28, 16))]
    d = ImageDraw.Draw(img)
    w = int(2.8 / 32 * n)
    d.line(pts, fill=glyph, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):               # round the end caps
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=glyph)

    return img.resize((px, px), Image.LANCZOS)


def _find_dashboard_window():
    """hwnd of a browser window already showing the dashboard, or None.

    A browser puts its *active* tab's title into the window title, so a window
    called "Daily Activity Tracker - Brave" is our page. The owning process is
    checked as well: the title on its own would also match a terminal or editor
    that merely has the app's name in it.
    """
    try:
        import psutil
        import win32gui
        import win32process
    except Exception:
        return None
    from classifier import BROWSER_EXES

    found = []

    def _visit(hwnd, _arg):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            if APP_NAME not in (win32gui.GetWindowText(hwnd) or ""):
                return
            _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid and psutil.Process(pid).name().lower() in BROWSER_EXES:
                found.append(hwnd)
        except Exception:
            pass          # a window that vanished mid-enumeration is not fatal

    try:
        win32gui.EnumWindows(_visit, None)
    except Exception:
        return None
    return found[0] if found else None


def _focus_window(hwnd):
    """Raise `hwnd`. Windows blocks SetForegroundWindow from a process that is
    not already in the foreground, so briefly attach to the input queue of
    whatever *is* — the documented way to be allowed to do this."""
    try:
        import win32api
        import win32con
        import win32gui
        import win32process
    except Exception:
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        current = win32gui.GetForegroundWindow()
        if current == hwnd:
            return True
        mine = win32api.GetCurrentThreadId()
        theirs = win32process.GetWindowThreadProcessId(current)[0] if current else 0
        attached = False
        if theirs and theirs != mine:
            try:
                win32process.AttachThreadInput(theirs, mine, True)
                attached = True
            except Exception:
                pass
        try:
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached:
                try:
                    win32process.AttachThreadInput(theirs, mine, False)
                except Exception:
                    pass
        return win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return False


def _open_dashboard():
    """Focus the dashboard if a browser already has it open, else open it.

    Every launch and every tray "Open Dashboard" used to leave behind another
    identical tab, and the single-instance path exists precisely to be hit over
    and over. Falls back to opening a tab whenever the window cannot be found
    or cannot be raised, so the command never silently does nothing.
    """
    hwnd = _find_dashboard_window()
    if hwnd and _focus_window(hwnd):
        return
    webbrowser.open(DASHBOARD_URL)


def main():
    if not _acquire_single_instance():
        print("[app] Another instance is already running — opening its dashboard.")
        _open_dashboard()
        sys.exit(0)

    backup_database()
    init_db()

    tracker = Tracker()
    tracker.start()
    server.TRACKER = tracker

    scheduler = Scheduler()
    scheduler.start()

    # Serve the dashboard in a background thread.
    flask_thread = threading.Thread(target=server.run, daemon=True)
    flask_thread.start()

    # Give Flask a moment, then open the dashboard once.
    time.sleep(1.2)
    _open_dashboard()

    # ---- system tray ------------------------------------------------------
    try:
        import pystray
        from pystray import MenuItem as Item, Menu
    except Exception as e:
        # Under pythonw this print goes nowhere, which is why a missing pystray
        # looked like "the tray icon just doesn't appear" with no explanation.
        _log.warning("tray unavailable (%s) - running headless, so there is no "
                     "tray icon and no Quit menu. Install pystray to get it "
                     "back. Dashboard: %s", e, DASHBOARD_URL)
        print(f"[app] tray unavailable ({e}); running headless. "
              f"Dashboard: {DASHBOARD_URL}")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            tracker.stop()
        return

    def on_open(icon, item):
        _open_dashboard()

    def on_report(icon, item):
        generate_report()
        _notify(icon, "Report generated for today.")

    def on_pause(icon, item):
        paused = tracker.toggle_pause()
        icon.update_menu()
        _notify(icon, "Tracking paused." if paused else "Tracking resumed.")

    def on_autostart(icon, item):
        enabled = autostart.toggle()
        icon.update_menu()
        _notify(icon, "Autostart on." if enabled else "Autostart off.")

    def on_quit(icon, item):
        tracker.stop()
        scheduler.stop()
        icon.stop()

    def _notify(icon, msg):
        try:
            icon.notify(msg, APP_NAME)
        except Exception:
            pass

    menu = Menu(
        Item("Open Dashboard", on_open, default=True),
        Item("Generate Report Now", on_report),
        Menu.SEPARATOR,
        Item(lambda item: "Resume Tracking" if tracker.paused else "Pause Tracking",
             on_pause),
        Item("Start on Login", on_autostart,
             checked=lambda item: autostart.is_enabled()),
        Menu.SEPARATOR,
        Item("Quit", on_quit),
    )

    icon = pystray.Icon("daily_tracker", _make_icon_image(), APP_NAME, menu)
    icon.run()


if __name__ == "__main__":
    _log.info("starting %s (%s)", APP_NAME, sys.executable)
    try:
        main()
    except SystemExit:                  # the single-instance early exit
        raise
    except Exception:
        # Under pythonw there is no console, so an unhandled crash here leaves
        # no trace at all - the launcher window flashes and nothing happens,
        # which is impossible to diagnose after the fact. Record it instead.
        _log.exception("app failed to start")
        raise
