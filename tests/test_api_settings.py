import pytest

import database
import llm
import server
import settings

LOCAL = "http://127.0.0.1:8765"


@pytest.fixture
def client(monkeypatch):
    database.init_db()
    monkeypatch.setattr(server.autostart, "is_enabled", lambda: False)
    c = server.app.test_client()
    c.environ_base["HTTP_HOST"] = "127.0.0.1:8765"
    return c


@pytest.fixture
def outside_appdata(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.delenv("APPDATA")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\nobody")


def _save(client, key, value, **kw):
    return client.post("/api/settings", json={"key": key, "value": value}, **kw)


def test_read(client):
    d = client.get("/api/settings").get_json()
    assert d["values"] == {
        "track_from": "09:00", "report_time": "18:00", "idle_minutes": 3,
        "project_roots": [], "ai_enabled": False,
        "ai_url": "http://localhost:1234/v1", "ai_model": ""}
    assert (d["locked"], d["roots"], d["autostart"], d["ai_remote"]) == ({}, [], False, False)


def test_save(client):
    r = _save(client, "track_from", None)
    assert r.status_code == 200 and r.get_json()["values"]["track_from"] is None
    assert settings.get("track_from") is None


def test_bad_value_explains_itself(client):
    r = _save(client, "idle_minutes", 0)
    assert r.status_code == 400
    assert r.get_json()["error"] == "Enter a whole number of minutes from 1 to 60."


def test_env_locked_setting_is_refused(client, monkeypatch):
    monkeypatch.setenv("AI_TODO_REPORT_TIME", "17:00")
    assert client.get("/api/settings").get_json()["locked"] == {
        "report_time": "AI_TODO_REPORT_TIME"}
    assert _save(client, "report_time", "19:00").status_code == 409
    assert not settings.is_saved("report_time")


@pytest.mark.parametrize("key", ["setup_done", "ai_enabled_since", "ignored_folders",
                                 "nope", None, ["x"]])
def test_internal_keys_are_not_settable(client, key):
    assert _save(client, key, True).status_code == 400


@pytest.mark.parametrize("body", [[1], "x", 5])
def test_an_odd_body_is_refused(client, body):
    for path in ("/api/settings", "/api/settings/test-ai"):
        assert client.post(path, json=body).status_code == 400


def test_refused_folder(client):
    r = _save(client, "project_roots", [{"path": "C:\\", "kind": "children"}])
    assert r.status_code == 400 and "drive" in r.get_json()["error"]


def test_folder_is_added_once(client, tmp_path, outside_appdata):
    root = {"path": str(tmp_path), "kind": "single"}
    d = _save(client, "project_roots", [root]).get_json()
    assert d["roots"] == [{**root, "missing": False, "projects": [tmp_path.name]}]
    again = {"path": str(tmp_path).upper() + "\\", "kind": "children"}
    assert _save(client, "project_roots", [root, again]).status_code == 400
    assert settings.get("project_roots") == [root]


def test_a_missing_saved_folder_does_not_block_other_changes(client, tmp_path, outside_appdata):
    gone = {"path": r"Z:\Unplugged", "kind": "children"}
    settings.set("project_roots", [gone])
    new = {"path": str(tmp_path), "kind": "single"}
    assert _save(client, "project_roots", [gone, new]).status_code == 200
    gone["kind"] = "single"
    assert _save(client, "project_roots", [gone, new]).status_code == 200
    assert settings.get("project_roots") == [gone, new]


def test_other_devices_and_sites_are_refused(client):
    assert client.get("/api/settings", base_url="http://192.168.1.5:8765",
                      environ_overrides={"HTTP_HOST": "192.168.1.5:8765"}).status_code == 403
    r = _save(client, "idle_minutes", 9, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and settings.get("idle_minutes") == 3


@pytest.mark.parametrize("url,remote", [
    ("http://localhost:1234/v1", False), ("http://127.0.0.1:1/v1", False),
    ("http://[::1]:1/v1", False), ("http://192.168.1.5:1234/v1", True),
    ("https://localhost.example.com/v1", True)])
def test_remote_ai_is_flagged(client, url, remote):
    assert _save(client, "ai_url", url).get_json()["ai_remote"] is remote


def test_test_ai_uses_the_typed_address(client, monkeypatch):
    monkeypatch.setattr(llm, "test_connection", lambda url=None: {"ok": True, "url": url})
    r = client.post("/api/settings/test-ai", json={"url": "http://localhost:5/v1/"})
    assert r.get_json()["url"] == "http://localhost:5/v1"
    assert client.post("/api/settings/test-ai", json={"url": "ftp://x"}).status_code == 400
    assert not settings.is_saved("ai_url")


def test_pick_folder(client, monkeypatch):
    import api_settings
    monkeypatch.setattr(api_settings, "_browse", lambda: "D:\\Work")
    assert client.post("/api/settings/pick-folder").get_json() == {"path": "D:\\Work"}
    monkeypatch.setattr(api_settings, "_browse", lambda: None)
    assert client.post("/api/settings/pick-folder").get_json() == {"path": None}

    def boom():
        raise OSError("no desktop")
    monkeypatch.setattr(api_settings, "_browse", boom)
    r = client.post("/api/settings/pick-folder")
    assert r.status_code == 500 and "Paste" in r.get_json()["error"]
    assert not api_settings._picking.locked()


def test_only_one_folder_window(client):
    import api_settings
    with api_settings._picking:
        assert client.post("/api/settings/pick-folder").status_code == 409


def test_an_address_can_be_checked_without_saving_it(client):
    before = client.get("/api/settings").get_json()["values"]["ai_url"]
    check = lambda url: client.post("/api/settings/check-address", json={"url": url})
    assert check("http://10.0.0.9:1234/v1").get_json()["remote"] is True
    assert check("http://localhost:1234/v1").get_json()["remote"] is False
    assert check("ftp://x").status_code == 400 and check(None).status_code == 400
    assert client.get("/api/settings").get_json()["values"]["ai_url"] == before
