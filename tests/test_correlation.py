import time

import pytest

import tracker


class FakeWatcher:
    """Stands in for the real watcher: one scripted event at a chosen time."""

    def __init__(self, ts=None, path=None):
        self.ts, self.path = ts, path

    def latest_between(self, start_ts, end_ts):
        if self.path is None:
            return None
        return self.path if start_ts <= self.ts <= end_ts else None


def _tracker_with(monkeypatch, fake):
    monkeypatch.setattr(tracker.watcher, "INSTANCE", fake)
    t = tracker.Tracker.__new__(tracker.Tracker)      # no thread, no hooks
    t._cur = None
    t._written = 0
    t._carry = None
    return t


def _session(t, start, app="Blender", project="GuessedFromTitle",
             category="3D / Modeling"):
    t._cur = {"day": "1999-01-01", "app": app, "title": "x",
              "category": category, "project": project,
              "start": start, "is_idle": False, "url": None}


def test_path_write_during_the_session_wins(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60)
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "Beetle Car"
    assert source == "path"
    assert path.endswith("car.blend")


def test_no_write_falls_back_to_the_title_guess(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert path is None
    assert source == "title"


# -- Review Focus 4: a write while another app was focused ------------------
def test_a_write_before_the_session_started_is_not_attributed(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 500,                 # during the PREVIOUS session
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"


def test_a_write_outside_every_root_falls_back(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10, path=r"C:\Users\lunay\Downloads\x.png")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"


def test_idle_sessions_are_never_given_a_project(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, app="(idle)", project=None)
    t._cur["is_idle"] = True
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project is None
    assert path is None
    assert source is None


# Layer 1: the module-level watcher.latest_between swallows a raising watcher
# before _resolve_project's own guard is reached (see the next-but-one test).
def test_a_raising_watcher_is_swallowed_before_the_resolver(monkeypatch):
    class Exploding:
        def latest_between(self, a, b):
            raise RuntimeError("boom")

    now = time.time()
    t = _tracker_with(monkeypatch, Exploding())
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"


def test_a_failing_resolver_reaches_the_except_and_falls_back(monkeypatch):
    # watcher.latest_between swallows its own errors, so the guard inside
    # _resolve_project is only reached when something *after* it raises.
    def boom(*a, **k):
        raise RuntimeError("resolver boom")

    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher(
        ts=now - 10, path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend"))
    monkeypatch.setattr(tracker.projects, "resolve", boom)
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now)
    assert project == "GuessedFromTitle"
    assert path is None
    assert source == "title"


def test_flush_uses_one_end_ts_and_writes_path_and_source(monkeypatch):
    captured = {}
    queried = {}
    car = r"D:\BlenderProjects\Beetle Car\Blender\car.blend"

    def fake_latest(start_ts, end_ts):
        queried["window"] = (start_ts, end_ts)
        return car

    def capture(*args, **kwargs):
        captured["args"], captured["kwargs"] = args, kwargs

    class TickingClock:
        # Strictly increasing on every read, so a second time.time() call in
        # _flush yields a different value and is caught on every run.
        def __init__(self, first):
            self.n = first - 1.0

        def time(self):
            self.n += 1.0
            return self.n

    t = _tracker_with(monkeypatch, None)
    _session(t, start=time.time() - 60)
    start = t._cur["start"]
    monkeypatch.setattr(tracker, "_time", TickingClock(start + 100.0))
    monkeypatch.setattr(tracker.watcher, "latest_between", fake_latest)
    real_resolve = tracker.projects.resolve
    monkeypatch.setattr(tracker.projects, "resolve",
                        lambda p, roots=None: real_resolve(p, [r"D:\BlenderProjects"]))
    monkeypatch.setattr(tracker, "add_activity", capture)

    t._flush()

    a, kw = captured["args"], captured["kwargs"]
    # add_activity(day, app, title, category, project, start_ts, end_ts, is_idle, ...)
    assert a[4] == "Beetle Car"
    assert a[5] == start
    assert a[6] == queried["window"][1]          # same end_ts as the watcher query
    assert queried["window"][0] == start
    assert kw["path"] == car
    assert kw["source"] == "path"
    assert kw["url"] is None
    assert t._cur is None
    assert t._written == 1


# -- Carrying a path-derived project across title-only session splits -------
ROOTS = [r"D:\BlenderProjects"]
BLEND = r"D:\BlenderProjects\Beetle Car\Blender\car.blend"


def _resolve_with_write(monkeypatch, t, now, app="Blender"):
    monkeypatch.setattr(tracker.watcher, "INSTANCE",
                        FakeWatcher(ts=now - 10, path=BLEND))
    _session(t, start=now - 60, app=app)
    return t._resolve_project(t._cur, now, roots=ROOTS)


def _resolve_without_write(monkeypatch, t, now, app="Blender", project="Guess",
                           is_idle=False):
    monkeypatch.setattr(tracker.watcher, "INSTANCE", FakeWatcher())
    _session(t, start=now - 30, app=app, project=project)
    t._cur["is_idle"] = is_idle
    return t._resolve_project(t._cur, now, roots=ROOTS)


def test_a_later_same_app_session_inherits_the_path_project(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    assert _resolve_with_write(monkeypatch, t, now)[2] == "path"
    project, path, source = _resolve_without_write(monkeypatch, t, now + 40)
    assert project == "Beetle Car"
    assert path == BLEND
    assert source == "carry"


def test_a_different_app_does_not_inherit_and_clears_the_carry(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _resolve_with_write(monkeypatch, t, now, app="Blender")
    project, path, source = _resolve_without_write(
        monkeypatch, t, now + 40, app="Photoshop", project="TitleGuess")
    assert (project, path, source) == ("TitleGuess", None, "title")
    assert t._carry is None
    # Returning to the first app must not resurrect the cleared carry.
    assert _resolve_without_write(monkeypatch, t, now + 80)[2] == "title"


def test_an_idle_session_neither_breaks_nor_clears_the_carry(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _resolve_with_write(monkeypatch, t, now)
    assert _resolve_without_write(monkeypatch, t, now + 40, app="Idle",
                                  is_idle=True) == (None, None, None)
    assert t._carry is not None
    project, _, source = _resolve_without_write(monkeypatch, t, now + 80)
    assert (project, source) == ("Beetle Car", "carry")


def test_a_fresh_write_replaces_an_existing_carry(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _resolve_with_write(monkeypatch, t, now)
    other = r"D:\BlenderProjects\Kailash_3D\Blender\temple.blend"
    monkeypatch.setattr(tracker.watcher, "INSTANCE",
                        FakeWatcher(ts=now + 100, path=other))
    _session(t, start=now + 90)
    project, path, source = t._resolve_project(t._cur, now + 110, roots=ROOTS)
    assert (project, source) == ("Kailash_3D", "path")
    project, path, source = _resolve_without_write(monkeypatch, t, now + 150)
    assert (project, path, source) == ("Kailash_3D", other, "carry")


# -- source is only "title" when the heuristic produced a project -----------
def test_no_write_and_no_title_project_records_no_source(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _session(t, start=now - 60, project=None)
    assert t._resolve_project(t._cur, now, roots=ROOTS) == (None, None, None)
    _session(t, start=now - 60, project="")
    assert t._resolve_project(t._cur, now, roots=ROOTS) == ("", None, None)


@pytest.mark.parametrize("category", ["Browser", "AI Assistant", "Other",
                                      "Leisure", "Communication", "Research"])
def test_a_write_during_a_non_authoring_session_is_not_credited(monkeypatch, category):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher(ts=now - 10,
        path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend"))
    _session(t, start=now - 60, app="Firefox", project="YouTube", category=category)
    project, path, source = t._resolve_project(t._cur, now, roots=[r"D:\BlenderProjects"])
    assert (project, path) == ("YouTube", None)
    assert t._carry is None                      # and it never starts a carry


def test_a_write_during_a_coding_session_is_credited(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher(ts=now - 10,
        path=r"D:\Script\Expo-Tracker\app\main.py"))
    _session(t, start=now - 60, app="VS Code", project="main", category="Coding")
    project, _, source = t._resolve_project(t._cur, now, roots=[r"D:\Script"])
    assert (project, source) == ("Expo-Tracker", "path")


def test_a_non_authoring_session_neither_uses_nor_clears_the_carry(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    roots = [r"D:\BlenderProjects"]
    _session(t, start=now - 60)
    assert t._resolve_project(t._cur, now, roots=roots)[2] == "path"
    carry = t._carry
    assert carry is not None
    fake.path = None                                  # no further writes
    _session(t, start=now + 1, app="Firefox", project="YouTube", category="Browser")
    project, path, source = t._resolve_project(t._cur, now + 30, roots=roots)
    assert (project, path, source) == ("YouTube", None, "title")
    assert t._carry is carry


def test_a_carry_survives_an_alt_tab_to_a_browser(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    roots = [r"D:\BlenderProjects"]
    _session(t, start=now - 60)
    t._resolve_project(t._cur, now, roots=roots)      # Blender save starts the carry
    fake.path = None
    _session(t, start=now + 1, app="Firefox", project="YouTube", category="Browser")
    t._resolve_project(t._cur, now + 30, roots=roots)
    _session(t, start=now + 31, project="GuessedFromTitle")   # back to Blender
    project, _, source = t._resolve_project(t._cur, now + 60, roots=roots)
    assert (project, source) == ("Beetle Car", "carry")


# -- The carry expires after CARRY_EXPIRY without a file-creating session ----
def _run(monkeypatch, t, start, end, app="Blender", category="3D / Modeling",
         write=False):
    """Resolve one session [start, end] (offsets from T); return the source."""
    T = 1_000_000.0
    monkeypatch.setattr(tracker.watcher, "INSTANCE",
                        FakeWatcher(ts=T + start + 1, path=BLEND) if write
                        else FakeWatcher())
    _session(t, start=T + start, app=app, project="TitleGuess",
             category=category)
    return t._resolve_project(t._cur, T + end, roots=ROOTS)


def test_the_carry_expiry_is_fifteen_minutes():
    assert tracker.CARRY_EXPIRY == 900


def test_the_carry_expires_after_hours_of_something_else(monkeypatch):
    t = _tracker_with(monkeypatch, FakeWatcher())
    assert _run(monkeypatch, t, -60, 0, write=True)[2] == "path"
    _run(monkeypatch, t, 0, 3 * 3600, app="Some Game", category="Leisure")
    project, path, source = _run(monkeypatch, t, 3 * 3600, 3 * 3600 + 60)
    assert (project, path, source) == ("TitleGuess", None, "title")
    assert t._carry is None


def test_a_short_lookup_keeps_the_carry(monkeypatch):
    t = _tracker_with(monkeypatch, FakeWatcher())
    _run(monkeypatch, t, -60, 0, write=True)
    _run(monkeypatch, t, 0, 600, app="Firefox", category="Browser")
    project, _, source = _run(monkeypatch, t, 600, 660)
    assert (project, source) == ("Beetle Car", "carry")


def test_back_to_back_carry_sessions_keep_refreshing_it(monkeypatch):
    t = _tracker_with(monkeypatch, FakeWatcher())
    _run(monkeypatch, t, -60, 0, write=True)
    # 1600 s after the save, but only 750 s after the carried session ended.
    assert _run(monkeypatch, t, 800, 850)[1:] == (BLEND, "carry")
    assert _run(monkeypatch, t, 1600, 1650)[1:] == (BLEND, "carry")


def test_the_expiry_counts_from_the_end_of_the_last_session(monkeypatch):
    t = _tracker_with(monkeypatch, FakeWatcher())
    _run(monkeypatch, t, -60, 0, write=True)
    assert _run(monkeypatch, t, 901, 960)[2] == "title"
