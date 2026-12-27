"""Headless launcher: tracker + scheduler + dashboard, no tray, no browser
pop-up. Useful for running on a server/preview or as a plain background task."""
from datetime import date

import server
import settings
from database import backup_database, init_db
from scheduler import Scheduler
from tracker import Tracker
import watcher


def main():
    backup_database()
    init_db()
    settings.adopt_existing_install(date.today().isoformat())
    watcher.follow_settings()
    tracker = Tracker()
    tracker.start()
    server.TRACKER = tracker
    Scheduler().start()
    server.run()  # blocks


if __name__ == "__main__":
    main()
