from datetime import date, time

import pytest

import database
import settings


@pytest.fixture(autouse=True)
def _db():
    database.init_db()


def _raw(key, value):
    with database.get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (key, value))
    settings.reset_cache()


def test_default_then_saved_then_env(monkeypatch):
    assert settings.get("track_from") == "09:00"
    settings.set("track_from", "10:30")
    settings.reset_cache()
    assert settings.get("track_from") == "10:30"
    monkeypatch.setenv("AI_TODO_WORK_START", "07:00")
    assert settings.get("track_from") == "07:00"
    assert settings.env_name("track_from") == "AI_TODO_WORK_START"


def test_defaults_match_the_spec():
    assert settings.DEFAULTS == {
        "setup_done": False, "track_from": "09:00", "report_time": "18:00",
        "idle_minutes": 3, "project_roots": [], "ignored_folders": [],
        "extra_leisure_apps": [], "extra_game_folders": [],
        "ai_enabled": False, "ai_enabled_since": None,
        "ai_url": "http://localhost:1234/v1", "ai_model": ""}


def test_all_day_is_none():
    settings.set("track_from", None)
    assert settings.track_from() is None


def test_times_are_parsed():
    settings.set("track_from", "8:05")
    assert settings.get("track_from") == "08:05"
    assert settings.track_from() == time(8, 5)
    assert settings.report_time() == time(18, 0)


@pytest.mark.parametrize("key,bad", [
    ("track_from", "25:00"), ("report_time", None), ("report_time", "6pm"),
    ("idle_minutes", 0), ("idle_minutes", 61), ("idle_minutes", True),
    ("idle_minutes", "5"), ("ai_enabled", "yes"), ("ai_url", "file:///x"),
    ("ai_url", ""), ("ai_url", "http://"), ("project_roots", "D:\\x"),
    ("project_roots", [{"path": "D:\\x", "kind": "other"}]), ("nope", 1)])
def test_bad_values_are_refused_and_nothing_changes(key, bad):
    with pytest.raises(settings.SettingError):
        settings.set(key, bad)
    assert not settings.is_saved(key)


def test_corrupt_saved_value_falls_back():
    _raw("idle_minutes", "{oops")
    assert settings.get("idle_minutes") == 3


def test_saved_value_of_the_wrong_kind_falls_back():
    _raw("idle_minutes", '"lots"')
    assert settings.get("idle_minutes") == 3


def test_missing_table_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "empty.db")
    settings.reset_cache()
    assert settings.get("report_time") == "18:00"


def test_bad_env_value_is_ignored(monkeypatch):
    monkeypatch.setenv("AI_TODO_REPORT_TIME", "teatime")
    assert settings.get("report_time") == "18:00"
    assert settings.env_name("report_time") is None


def test_idle_env_is_seconds(monkeypatch):
    assert settings.idle_seconds() == 180
    monkeypatch.setenv("AI_TODO_IDLE_THRESHOLD", "90")
    assert settings.idle_seconds() == 90
    assert settings.env_name("idle_minutes") == "AI_TODO_IDLE_THRESHOLD"


def test_ai_address_loses_its_trailing_slash():
    settings.set("ai_url", "http://localhost:1234/v1/")
    assert settings.get("ai_url") == "http://localhost:1234/v1"


def test_a_returned_list_cannot_change_the_saved_one():
    settings.get("project_roots").append("junk")
    assert settings.get("project_roots") == []


def test_listener_gets_value_and_a_bad_one_is_contained():
    seen = []

    def bad(_v):
        raise RuntimeError("no")
    settings.subscribe("idle_minutes", bad)
    settings.subscribe("idle_minutes", seen.append)
    try:
        settings.set("idle_minutes", 7)
    finally:
        settings._listeners["idle_minutes"].remove(bad)
        settings._listeners["idle_minutes"].remove(seen.append)
    assert seen == [7]


def test_turning_ai_on_records_the_day():
    settings.set("ai_enabled", True)
    assert settings.get("ai_enabled_since") == date.today().isoformat()
    settings.set("ai_enabled_since", "2026-01-01")
    settings.set("ai_enabled", True)
    assert settings.get("ai_enabled_since") == "2026-01-01"
