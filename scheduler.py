"""Background scheduler:
  - daily report generation at the time chosen in Settings
  - daily to-do carry-over on a new day
  - auto-upgrade of rule-based reports to model-generated once LM Studio is
    online (never re-touches reports already produced by the model)."""
import threading
from datetime import datetime

import llm
import settings
import watcher
from database import (
    carry_over_todos,
    get_non_ai_report_days,
    get_report,
    meta_get,
    meta_set,
)
from summarizer import generate_report


def upgrade_pending_reports():
    """Regenerate any rule-based report with the model, if LM Studio is online.
    Model-generated reports are left untouched. Returns the list of days
    upgraded. Shared by the scheduler loop and the dashboard Test tools."""
    upgraded = []
    since = settings.get("ai_enabled_since")
    if not settings.get("ai_enabled") or not since:
        return upgraded
    # Only days since AI was switched on: turning it on must not rewrite
    # months of older reports.
    pending = [d for d in get_non_ai_report_days(llm.ENGINE_PREFIX) if d >= since]
    if not pending or not llm.is_online():
        return upgraded
    for day in pending:
        res = generate_report(day, ai_only=True)
        if res.get("engine"):
            upgraded.append(day)
    return upgraded


class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run(self):
        # Do carry-over immediately on startup for the current day.
        self._maybe_carry_over()
        while not self._stop.is_set():
            watcher.check()             # first: a report below can take minutes
            try:
                self._maybe_carry_over()
                self._maybe_report()
                self._upgrade_pending()
            except Exception as e:
                print(f"[scheduler] error: {e}")
            self._stop.wait(30)

    def _maybe_carry_over(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if meta_get("last_carryover_day") != today:
            carry_over_todos(today)
            meta_set("last_carryover_day", today)

    def _maybe_report(self):
        if not settings.get("setup_done"):
            return
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        # At/after the report time, if today's report hasn't been auto-generated yet.
        if now.time() >= settings.report_time() and meta_get("auto_report_day") != today:
            rep = get_report(today)
            # Generate the end-of-day report unless the user has hand-edited
            # today's — a stale auto/preview report (edited=0) is refreshed so
            # it always captures the full day; hand-edits (edited=1) are kept.
            if rep is None or not rep.get("edited"):
                generate_report(today)
            meta_set("auto_report_day", today)
            print(f"[scheduler] auto-generated report for {today}")

    def _upgrade_pending(self):
        """Once LM Studio is reachable, regenerate any rule-based report with
        the model. Model-generated reports are left untouched."""
        for day in upgrade_pending_reports():
            print(f"[scheduler] upgraded {day} report -> model-generated")
