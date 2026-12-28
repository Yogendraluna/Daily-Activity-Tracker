"""Nothing is recorded or written until the user finishes setup."""
import pytest

import database
import scheduler
import server
import settings
import tracker


@pytest.fixture(autouse=True)
def _db():
    database.init_db()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server.autostart, "is_enabled", lambda: False)
    c = server.app.test_client()
    c.environ_base["HTTP_HOST"] = "127.0.0.1:8765"
    return c


@pytest.fixture
def ticking(monkeypatch):
    settings.set("track_from", None)
    windows = iter(["a.blend", "b.blend", "c.blend", "d.blend"])
    monkeypatch.setattr(tracker, "_is_locked", lambda: False)
    monkeypatch.setattr(tracker, "_idle_seconds", lambda: 0)
    monkeypatch.setattr(tracker, "_foreground",
                        lambda: ("blender.exe", next(windows) + " - Blender", 1, None))
    clock = [1_800_000_000.0]

    def now():
        clock[0] += 60
        return clock[0]
    monkeypatch.setattr(tracker, "_time", type("T", (), {"time": staticmethod(now)}))
    t = tracker.Tracker()
    yield t
    tracker.INSTANCE = None


def _rows():
    with database.get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM activity").fetchone()[0]


def test_nothing_recorded_before_setup(ticking):
    ticking._tick()
    ticking._tick()
    ticking.ignore_hours = True
    ticking._tick()
    assert ticking.snapshot_open() is None and _rows() == 0


def test_no_idle_time_recorded_before_setup(ticking, monkeypatch):
    monkeypatch.setattr(tracker, "_idle_seconds", lambda: 900)
    ticking._tick()
    assert ticking.snapshot_open() is None


def test_tracking_starts_after_finish(ticking, client):
    ticking._tick()
    assert client.post("/api/setup/finish").status_code == 200
    ticking._tick()
    ticking._tick()
    assert ticking.snapshot_open()["app"] == "Blender" and _rows() == 1


def test_no_report_before_setup(monkeypatch):
    made = []
    monkeypatch.setattr(scheduler, "generate_report", lambda d, **k: made.append(d) or {})
    settings.set("report_time", "00:00")
    s = scheduler.Scheduler()
    s._maybe_report()
    assert made == [] and database.meta_get("auto_report_day") is None
    settings.set("setup_done", True)
    s._maybe_report()
    assert len(made) == 1


def test_finish_twice_is_harmless(client):
    for _ in range(2):
        r = client.post("/api/setup/finish")
        assert r.status_code == 200 and r.get_json() == {"setup_done": True}
    assert settings.get("setup_done") is True
    assert settings.get("track_from") == "09:00" and not settings.is_saved("track_from")


def test_finish_is_refused_from_another_site(client):
    r = client.post("/api/setup/finish", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and settings.get("setup_done") is False


def test_status_reports_setup(client):
    assert client.get("/api/status").get_json()["setup_done"] is False
    settings.set("setup_done", True)
    assert client.get("/api/status").get_json()["setup_done"] is True


def test_test_tools_hidden_by_default(client):
    assert client.get("/api/status").get_json()["dev"] is False
    assert client.get("/api/test/state").status_code == 404
    for name in ("ignore-hours", "seed", "upgrade", "clear"):
        assert client.post("/api/test/" + name, json={}).status_code == 404


def test_test_tools_available_in_dev(client, monkeypatch):
    monkeypatch.setenv("AI_TODO_DEV", "1")
    monkeypatch.setattr(server.llm, "is_online", lambda: False)
    assert client.get("/api/status").get_json()["dev"] is True
    assert client.get("/api/test/state").status_code == 200


@pytest.mark.parametrize("report_time,reports_today", [("00:00", False), ("23:59", True)])
def test_no_empty_report_when_setup_ends_after_report_time(client, report_time, reports_today):
    """Setup finished in the evening: a report now would cover an empty day."""
    settings.set("report_time", report_time)
    client.post("/api/setup/finish")
    skipped = database.meta_get("auto_report_day") is not None
    assert skipped is not reports_today


def test_finishing_again_never_cancels_todays_report(client):
    settings.set("setup_done", True)
    settings.set("report_time", "00:00")
    client.post("/api/setup/finish")
    assert database.meta_get("auto_report_day") is None
