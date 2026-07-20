"""Daily Activity Tracker — entry point.

Starts the background tracker + scheduler, serves the local dashboard, and
shows a Windows system-tray icon. Runs quietly in the background.
"""
import sys
import threading
import time
import webbrowser

import server
from config import APP_NAME, DASHBOARD_URL
from database import backup_database, init_db
from scheduler import Scheduler
from summarizer import generate_report
from tracker import Tracker
import autostart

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


def _make_icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=(124, 156, 255, 255))
    d.pieslice((6, 6, 58, 58), 90, 270, fill=(88, 214, 160, 255))
    d.ellipse((22, 22, 42, 42), fill=(14, 17, 22, 255))
    return img


def _open_dashboard():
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
    main()
