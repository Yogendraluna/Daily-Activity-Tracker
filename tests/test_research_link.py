import types

import pytest

import classifier
import database
import research
import settings
import tracker

T0 = 1_000_000.0
BLENDER_FILE = r"D:\BlenderProjects\Beetle Car\Blender\car.blend"


class FakeWatcher:
    """One scripted file write at a chosen time."""

    def __init__(self, ts=None, path=None):
        self.ts, self.path = ts, path

    def latest_between(self, start_ts, end_ts):
        if self.path is None:
            return None
        return self.path if start_ts <= self.ts <= end_ts else None


class Rig:
    """A Tracker with no thread, a fake clock, and captured rows."""

    def __init__(self, monkeypatch):
        self.rows = []
        database.init_db()
        settings.set("setup_done", True)
        settings.set("project_roots",
                     [{"path": r"D:\BlenderProjects", "kind": "children"}])
        self.clock = [T0]
        monkeypatch.setattr(tracker, "_time",
                            types.SimpleNamespace(time=lambda: self.clock[0]))
        monkeypatch.setattr(tracker, "add_activity", self._capture)
        monkeypatch.setattr(tracker.watcher, "INSTANCE", FakeWatcher())
        self.monkeypatch = monkeypatch
        t = tracker.Tracker.__new__(tracker.Tracker)      # no thread, no hooks
        t._cur = None
        t._written = 0
        t._carry = None
        t._anchor = None
        self.t = t

    def _capture(self, day, app, title, category, project, start, end,
                 is_idle, **kw):
        self.rows.append(dict(app=app, title=title, category=category,
                              project=project, start=start, end=end,
                              is_idle=is_idle, **kw))

    def run(self, start, end, category, *, app="X", project=None, topic=None,
            write=False, is_idle=False):
        """Open a session at `start`, flush it at `end`; return the row."""
        self.monkeypatch.setattr(
            tracker.watcher, "INSTANCE",
            FakeWatcher(ts=T0 + start + 1, path=BLENDER_FILE) if write
            else FakeWatcher())
        self.t._cur = {"day": "1999-01-01", "app": app, "title": "x",
                       "category": category, "project": project,
                       "start": T0 + start, "is_idle": is_idle, "url": None,
                       "topic": topic}
        self.clock[0] = T0 + end
        self.t._flush()
        return self.rows[-1]


@pytest.fixture
def rig(monkeypatch):
    return Rig(monkeypatch)


def _save_beetle_car(rig):
    row = rig.run(-60, 0, "3D / Modeling", app="Blender", project="Guess",
                  write=True)
    assert (row["project"], row["source"]) == ("Beetle Car", "path")


def test_research_within_15_minutes_of_a_saved_project_is_credited_to_it(rig):
    _save_beetle_car(rig)
    row = rig.run(600, 700, "Research", app="Firefox", topic="Blender")
    assert row["project"] == "Beetle Car"
    assert row["source"] == "research"
    assert row["topic"] == "Blender"
    assert row["path"] is None


def test_research_after_15_minutes_becomes_learning(rig):
    _save_beetle_car(rig)
    row = rig.run(901, 1000, "Research", app="Firefox", topic="Unreal Engine")
    assert row["project"] is None
    assert row["source"] == "learning"
    assert row["topic"] == "Unreal Engine"


def test_a_run_of_tutorials_stays_on_the_project(rig):
    _save_beetle_car(rig)
    first = rig.run(600, 1400, "Research", app="Firefox", topic="Blender")
    second = rig.run(1450, 1600, "Research", app="Firefox", topic="Blender")
    assert first["source"] == "research"
    assert (second["project"], second["source"]) == ("Beetle Car", "research")


def _chain_with_blip(rig, blip_seconds):
    _save_beetle_car(rig)
    rig.run(600, 1400, "Research", app="Firefox", topic="Blender")
    rig.run(1400, 1400 + blip_seconds, "Communication", app="Slack")
    start = 1400 + blip_seconds + 50
    return rig.run(start, start + 100, "Research", app="Firefox",
                   topic="Blender")


def test_a_non_research_session_of_two_minutes_breaks_the_chain(rig):
    row = _chain_with_blip(rig, 120)
    assert (row["project"], row["source"]) == (None, "learning")


def test_a_short_non_research_blip_does_not_break_the_chain(rig):
    row = _chain_with_blip(rig, 119)
    assert (row["project"], row["source"]) == ("Beetle Car", "research")


def test_title_derived_projects_never_anchor_research(rig):
    # No file write: the project is only a title guess (source "title").
    row = rig.run(-60, 0, "3D / Modeling", app="Blender", project="Guess")
    assert row["source"] == "title"
    row = rig.run(60, 160, "Research", app="Firefox", topic="Blender")
    assert (row["project"], row["source"]) == (None, "learning")


def test_youtube_studio_is_channel_work(rig):
    row = rig.run(0, 100, "YouTube Channel", app="Firefox")
    assert row["project"] == "YouTube channel"
    assert row["source"] == "channel"
    assert row["path"] is None


def test_idle_does_not_break_the_chain(rig):
    _save_beetle_car(rig)
    rig.run(100, 400, "Idle", app="(idle)", is_idle=True)
    row = rig.run(450, 500, "Research", app="Firefox", topic="Blender")
    assert (row["project"], row["source"]) == ("Beetle Car", "research")


def test_learning_session_leaves_the_anchor_alone(rig):
    _save_beetle_car(rig)
    rig.run(901, 1000, "Research", app="Firefox", topic="Unreal Engine")
    assert rig.t._anchor == ("Beetle Car", T0)


def test_snapshot_open_reports_the_topic(rig):
    rig.t._cur = {"day": "d", "app": "a", "title": "t", "category": "Research",
                  "project": None, "start": T0, "is_idle": False, "url": None,
                  "topic": "Blender"}
    assert rig.t.snapshot_open()["topic"] == "Blender"
    del rig.t._cur["topic"]
    assert rig.t.snapshot_open()["topic"] is None


# -- the browser branch of _tick ---------------------------------------------
def _ticking(monkeypatch, exe, title, url=None):
    rig = Rig(monkeypatch)
    monkeypatch.setattr(tracker, "_is_locked", lambda: False)
    monkeypatch.setattr(tracker, "_idle_seconds", lambda: 0)
    monkeypatch.setattr(tracker, "_foreground",
                        lambda: (exe, title, 1234, "C:/apps/" + exe))
    monkeypatch.setattr(tracker.browser_url, "get_url_safe", lambda hwnd: url)
    t = rig.t
    t.paused = False
    t.ignore_hours = True
    t._dormant = False
    return t


def test_classification_failure_records_a_plain_browser_session(monkeypatch):
    t = _ticking(monkeypatch, "firefox.exe", "Some Page - Mozilla Firefox")

    def boom(title, url):
        raise RuntimeError("boom")

    monkeypatch.setattr(research, "classify_page", boom)
    t._tick()
    assert t._cur is not None
    assert t._cur["category"] == "Browser"
    assert t._cur["topic"] is None


@pytest.mark.parametrize("exe", sorted(classifier.BROWSER_EXES))
def test_every_browser_exe_is_classified(monkeypatch, exe):
    t = _ticking(monkeypatch, exe, "Blender Tutorial")
    t._tick()
    assert t._cur["category"] == "Research"
    assert t._cur["topic"] == "Blender"


def test_a_browser_session_without_a_url_is_still_classified(monkeypatch):
    t = _ticking(monkeypatch, "firefox.exe",
                 "Game of Thrones (2011-2019) - 1Shows - Mozilla Firefox")
    t._tick()
    assert t._cur["category"] == "Leisure"


def test_a_carry_session_moves_the_anchor(rig):
    # The save is at t=0; the session the user leaves for a tutorial is a later
    # Blender session with no write of its own (source "carry"). Research at
    # t=1500 is 1500 s after the save, so it can only link via the carry.
    _save_beetle_car(rig)
    carried = rig.run(0, 1000, "3D / Modeling", app="Blender", project="Guess")
    assert (carried["project"], carried["source"]) == ("Beetle Car", "carry")
    row = rig.run(1500, 1600, "Research", app="Firefox", topic="Blender")
    assert (row["project"], row["source"]) == ("Beetle Car", "research")
