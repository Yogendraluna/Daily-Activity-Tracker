"""Settings take effect while the app runs, without a restart."""
from datetime import date, datetime, timedelta

import pytest

import classifier
import database
import llm
import scheduler
import server
import settings
import summarizer
import tracker


@pytest.fixture(autouse=True)
def _db():
    database.init_db()
    settings.set("setup_done", True)


@pytest.fixture
def ticking(monkeypatch):
    monkeypatch.setattr(tracker, "_is_locked", lambda: False)
    monkeypatch.setattr(tracker, "_idle_seconds", lambda: 0)
    monkeypatch.setattr(tracker, "_foreground",
                        lambda: ("blender.exe", "a.blend - Blender", 1, None))
    t = tracker.Tracker()
    yield t
    tracker.INSTANCE = None


def test_new_start_time_applies_on_next_tick(ticking, monkeypatch):
    class Morning(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 1, 8, 0)
    monkeypatch.setattr(tracker, "datetime", Morning)
    ticking._tick()
    assert ticking.snapshot_open() is None              # 08:00 is before 09:00
    settings.set("track_from", None)
    ticking._tick()
    assert ticking.snapshot_open()["app"] == "Blender"


def test_idle_minutes_applies_live(ticking, monkeypatch):
    settings.set("track_from", None)
    monkeypatch.setattr(tracker, "_idle_seconds", lambda: 240)
    ticking._tick()
    assert ticking.snapshot_open()["is_idle"]
    settings.set("idle_minutes", 5)
    ticking._tick()
    assert ticking.snapshot_open()["app"] == "Blender"


def test_report_time_applies_live(monkeypatch):
    made = []
    monkeypatch.setattr(scheduler, "generate_report", lambda d: made.append(d))
    soon = datetime.now() + timedelta(minutes=2)
    if soon.date() != date.today():
        pytest.skip("too close to midnight")
    settings.set("report_time", soon.strftime("%H:%M"))
    s = scheduler.Scheduler()
    s._maybe_report()
    assert made == []
    settings.set("report_time", "00:00")
    s._maybe_report()
    assert made == [date.today().isoformat()]


def test_ai_off_never_calls_the_model(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a, **k: pytest.fail("model called"))
    assert summarizer.generate_report("2026-12-01")["engine"] == "rule-based"


def test_ai_on_calls_the_model(monkeypatch):
    settings.set("ai_enabled", True)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: ("## Work Done\n1. Did it", "m"))
    assert summarizer.generate_report("2026-12-01")["engine"] == "lmstudio:m"


def test_ai_on_upgrades_only_from_enabled_day(monkeypatch):
    for day in ("2026-12-01", "2026-12-10"):
        database.save_report(day, "x", "rule-based", 1.0, tasks=[])
    settings.set("ai_enabled", True)
    settings.set("ai_enabled_since", "2026-12-05")
    monkeypatch.setattr(llm, "is_online", lambda: True)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: ("## Work Done\n1. Did it", "m"))
    assert scheduler.upgrade_pending_reports() == ["2026-12-10"]


def test_ai_off_upgrades_nothing(monkeypatch):
    database.save_report("2026-12-10", "x", "rule-based", 1.0, tasks=[])
    monkeypatch.setattr(llm, "is_online", lambda: pytest.fail("model asked"))
    assert scheduler.upgrade_pending_reports() == []


def test_ai_url_change_is_used_at_once(monkeypatch):
    asked = []

    def fake_get(path, timeout=4, url=None):
        asked.append(url)
        return {"data": [{"id": "gemma"}]}
    monkeypatch.setattr(llm, "_get", fake_get)
    llm._loaded_ids()
    llm._loaded_ids()                                   # cached
    settings.set("ai_url", "http://localhost:9999/v1")
    llm._loaded_ids()
    assert asked == ["http://localhost:1234/v1", "http://localhost:9999/v1"]


def test_connection_test_explains_each_outcome(monkeypatch):
    def respond(data):
        monkeypatch.setattr(llm, "_get", lambda *a, **k: data)
    respond({"data": [{"id": "gemma"}, {"id": "text-embed"}]})
    r = llm.test_connection()
    assert r["ok"] and r["models"] == ["gemma"]
    respond({"data": [{"id": "text-embed"}]})
    r = llm.test_connection()
    assert not r["ok"] and "no chat model" in r["message"]

    def down(*a, **k):
        raise OSError("refused")
    monkeypatch.setattr(llm, "_get", down)
    r = llm.test_connection("http://localhost:1/v1")
    assert not r["ok"] and "http://localhost:1/v1" in r["message"]
    respond(["unexpected"])
    assert not llm.test_connection()["ok"]


def test_extra_game_folder_is_leisure():
    settings.set("extra_game_folders", ["E:\\MyGames"])

    def cat(path):
        return classifier.classify("y.exe", "Y", exe_path=path)[1]
    assert cat(r"E:\MyGames\x\y.exe") == "Leisure"
    assert cat("e:/mygames/y.exe") == "Leisure"
    assert cat(r"E:\MyGamesWork\y.exe") == "Other"


def test_extra_leisure_app():
    settings.set("extra_leisure_apps", ["IndieGame.exe"])
    assert classifier.classify("indiegame.exe", "x")[1] == "Leisure"


def test_status_separates_wanted_from_online(monkeypatch):
    client = server.app.test_client()
    monkeypatch.setattr(server.autostart, "is_enabled", lambda: False)
    monkeypatch.setattr(llm, "is_online", lambda: True)
    monkeypatch.setattr(llm, "detect_model", lambda: "m")
    s = client.get("/api/status", base_url="http://127.0.0.1").get_json()
    assert (s["ai_wanted"], s["ai_enabled"]) == (False, False)
    settings.set("ai_enabled", True)
    s = client.get("/api/status", base_url="http://127.0.0.1").get_json()
    assert (s["ai_wanted"], s["ai_enabled"]) == (True, True)
