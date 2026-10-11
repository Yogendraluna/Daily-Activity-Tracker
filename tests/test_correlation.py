import time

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
    return t


def _session(t, start, app="Blender", project="GuessedFromTitle"):
    t._cur = {"day": "1999-01-01", "app": app, "title": "x",
              "category": "3D / Modeling", "project": project,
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


def test_a_broken_watcher_never_breaks_the_flush(monkeypatch):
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
