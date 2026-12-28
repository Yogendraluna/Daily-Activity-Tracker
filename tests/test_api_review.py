from datetime import datetime

import pytest

import database
import rules
import server

DAY = "2026-12-10"
TODAY = datetime.now().strftime("%Y-%m-%d")


@pytest.fixture
def client(monkeypatch):
    database.init_db()
    for t in (0, 700):
        database.add_activity(DAY, "Google Chrome", "Board", "Browser", "Board", t, t + 700, 0)
    monkeypatch.setattr("tracker.live_session", lambda: None)
    c = server.app.test_client()
    c.environ_base["HTTP_HOST"] = "127.0.0.1:8765"
    return c


def _ids(client):
    return client.get("/api/review/" + DAY).get_json()["blocks"][0]["ids"]


def _correct(client, **body):
    return client.post(f"/api/review/{DAY}/correct",
                       json={"ids": _ids(client), "changes": {"project": "A"}, **body})


def _counts():
    with database.get_conn() as conn:
        return tuple(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in ("corrections", "rules"))


def test_read(client):
    d = client.get("/api/review/" + DAY).get_json()
    assert (d["day"], d["attention"], d["reviewed"], d["live"]) == (DAY, 1, False, None)
    b = d["blocks"][0]
    assert b["entries"] == 2 and len(b["items"]) == 2
    assert b["suggest"] == {"app": "Google Chrome", "title_contains": "Board"}
    assert d["categories"] == ["Browser"] and d["projects"] == []


def test_correct_undo_and_reset(client):
    d = _correct(client).get_json()
    assert d["blocks"][0]["project"] == "A" and d["blocks"][0]["origin"] == "correction"
    assert d["rule_id"] is None
    d = client.post("/api/review/undo", json={"correction_id": d["correction_id"], "day": DAY}).get_json()
    assert d["blocks"][0]["project"] is None
    ids = _correct(client).get_json()["blocks"][0]["ids"]
    d = client.post(f"/api/review/{DAY}/reset", json={"ids": ids}).get_json()
    assert d["blocks"][0]["origin"] == "detected"


def test_correct_with_rule_everywhere_and_undo(client):
    d = _correct(client, rule={"conditions": {"app": "Chrome"}, "scope": "all"}).get_json()
    assert rules.active_rules()[0]["from_day"] is None
    client.post("/api/review/undo", json={"correction_id": d["correction_id"],
                                          "rule_id": d["rule_id"], "day": DAY})
    assert rules.active_rules() == []


def test_scope_today_starts_today_even_when_correcting_an_old_day(client):
    _correct(client, rule={"conditions": {"app": "Chrome"}, "scope": "today"})
    assert rules.active_rules()[0]["from_day"] == TODAY


def test_same_save_twice_makes_one_rule(client):
    body = {"rule": {"conditions": {"app": "Chrome"}, "scope": "all"}}
    first = _correct(client, **body).get_json()
    second = _correct(client, **body).get_json()
    assert len(rules.active_rules()) == 1
    # Undoing the second save must not take away the rule the first one made.
    assert first["rule_id"] and second["rule_id"] is None


@pytest.mark.parametrize("body", [
    {"ids": [999]}, {"ids": []}, {"changes": {}}, {"changes": {"title": "x"}},
    {"rule": {"conditions": {"app": ""}, "scope": "all"}},
    {"rule": {"conditions": {"app": "x"}, "scope": "never"}}, {"rule": "x"}])
def test_bad_requests_save_nothing(client, body):
    r = _correct(client, **body)
    assert r.status_code == 400 and r.get_json()["error"] and _counts() == (0, 0)


@pytest.mark.parametrize("day", ["2026-02-30", "today", "2026-1-1", "20261210"])
def test_invalid_day_is_refused(client, day):
    assert client.get("/api/review/" + day).status_code == 400
    assert client.post(f"/api/review/{day}/reviewed", json={"on": True}).status_code == 400


@pytest.mark.parametrize("path", ["/api/review/undo", "/api/rules/preview", "/api/rules/1",
                                  "/api/rules/1/remove", f"/api/review/{DAY}/correct",
                                  f"/api/review/{DAY}/reset", f"/api/review/{DAY}/reviewed"])
def test_odd_bodies_are_refused(client, path):
    for body in ([1], "x", {}):
        assert client.post(path, json=body).status_code == 400, body


def test_reviewed(client):
    assert client.post(f"/api/review/{DAY}/reviewed", json={"on": True}).get_json() == {"reviewed": True}
    assert client.get("/api/review/" + DAY).get_json()["reviewed"] is True
    assert client.post(f"/api/review/{DAY}/reviewed", json={"on": False}).get_json() == {"reviewed": False}


def test_preview(client):
    database.add_activity(TODAY, "Chrome", "Board", "Browser", None, 0, 60, 0)
    r = client.post("/api/rules/preview", json={"conditions": {"app": "Chrome"}})
    assert r.get_json()["matches"] >= 1


def test_rules_list_edit_and_remove(client):
    a = rules.add_rule({"app": "Chrome", "title_contains": "Figma"},
                       {"project": "Client A", "is_work": True}, None, 1.0)
    d = client.get("/api/rules").get_json()["rules"]
    assert d[0]["text"] == "Chrome, title contains “Figma” → Client A, counts as work"
    d = client.post(f"/api/rules/{a}", json={
        "conditions": {"site": "x.com"},
        "changes": {"project": None, "category": "Admin", "is_work": False}}).get_json()["rules"]
    assert d[0]["text"] == "x.com → no project, Admin, does not count as work"
    assert client.post(f"/api/rules/{a}", json={"conditions": {"app": "x"},
                                               "changes": {"project": "B"}}).status_code == 400
    new = d[0]["id"]
    assert client.post(f"/api/rules/{new}/remove", json={"mode": "stop"}).get_json() == {"rules": []}
    assert rules.all_rules()[-1]["until_day"] == TODAY
    b = rules.add_rule({"detected_project": "P"}, {"category": "C"}, None, 1.0)
    assert client.post(f"/api/rules/{b}/remove", json={"mode": "everywhere"}).get_json() == {"rules": []}
    assert rules.all_rules()[-1]["removed_ts"]
    assert client.post(f"/api/rules/{b}/remove", json={"mode": "?"}).status_code == 400


def test_live_entry_is_shown(client, monkeypatch):
    live = {"app": "Discord", "title": "x", "category": "Communication", "project": "x",
            "is_idle": False, "url": None, "topic": None, "start_ts": 5, "elapsed": 90}
    monkeypatch.setattr("tracker.live_session", lambda: live)
    assert client.get("/api/review/" + DAY).get_json()["live"] is None
    got = client.get("/api/review/" + TODAY).get_json()["live"]
    assert (got["app"], got["project"], got["seconds"]) == ("Discord", None, 90)


def test_other_devices_and_sites_are_refused(client):
    for path in ("/api/review/" + DAY, "/api/rules"):
        assert client.get(path, environ_overrides={"HTTP_HOST": "192.168.1.5:8765"},
                          base_url="http://192.168.1.5:8765").status_code == 403
    r = client.post(f"/api/review/{DAY}/reviewed", json={"on": True},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_adding_a_rule_afterwards_replaces_the_first_save(client):
    ids = _ids(client)
    first = _correct(client).get_json()["correction_id"]
    d = _correct(client, ids=ids, replaces=first,
                 rule={"conditions": {"app": "Google Chrome"}, "scope": "all"}).get_json()
    assert len(rules.corrections_for(DAY)[ids[0]]) == 1
    d = client.post("/api/review/undo", json={"correction_id": d["correction_id"],
                                              "rule_id": d["rule_id"], "day": DAY}).get_json()
    assert d["blocks"][0]["origin"] == "detected"


def test_a_refused_second_save_keeps_the_first(client):
    ids = _ids(client)
    first = _correct(client).get_json()["correction_id"]
    assert _correct(client, ids=ids, replaces=first, changes={}).status_code == 400
    assert _correct(client, ids=ids, replaces="x").status_code == 400
    assert rules.corrections_for(DAY)[ids[0]] == [{"project": "A"}]


def test_screen_knows_when_work_follows_the_category(client):
    d = client.get("/api/review/" + DAY).get_json()
    assert "Leisure" in d["non_work"] and d["blocks"][0]["work_follows"] is True
    d = _correct(client, changes={"is_work": True}).get_json()
    assert d["blocks"][0]["work_follows"] is False


def test_live_entry_follows_rules(client, monkeypatch):
    live = {"app": "Discord", "title": "x", "category": "Communication", "project": None,
            "is_idle": False, "url": None, "topic": None, "start_ts": 5, "elapsed": 90}
    monkeypatch.setattr("tracker.live_session", lambda: live)
    rules.add_rule({"app": "Discord"}, {"project": "Team"}, None, 1.0)
    assert client.get("/api/review/" + TODAY).get_json()["live"]["project"] == "Team"


def test_only_a_rule_that_really_does_the_same_is_reused(client):
    body = {"rule": {"conditions": {"app": "Google Chrome"}, "scope": "all"}}
    first = _correct(client, **body).get_json()["rule_id"]
    today = _correct(client, rule={**body["rule"], "scope": "today"}).get_json()["rule_id"]
    assert today and today != first
    rules.stop_rule(first, TODAY, 5.0)
    assert _correct(client, **body).get_json()["rule_id"]
