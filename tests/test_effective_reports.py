"""Everything shown or written about a day follows the corrected day."""
from datetime import datetime

import pytest

import database
import llm
import rules
import server
import settings
import summarizer

DAY = "2026-12-10"
TODAY = datetime.now().strftime("%Y-%m-%d")


@pytest.fixture(autouse=True)
def day(monkeypatch, tmp_path):
    database.init_db()
    monkeypatch.setattr(summarizer, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(summarizer.tracker, "live_session", lambda: None)
    add = database.add_activity
    add(DAY, "Chrome", "Board", "Browser", "Board", 0, 600, 0)
    add(DAY, "(idle)", "", "Idle", None, 600, 1500, 1)
    add(DAY, "Firefox", "Rig", "Research", None, 1500, 2100, 0, source="learning", topic="Blender")
    return {r["app"]: r["id"] for r in database.get_activity(DAY)}


@pytest.fixture
def client():
    c = server.app.test_client()
    c.environ_base["HTTP_HOST"] = "127.0.0.1:8765"
    return c


def fix(ids, **changes):
    return rules.add_correction(DAY, [ids], changes, 1.0)


def _today(client):
    return client.get("/api/today?day=" + DAY).get_json()


def test_corrected_project_is_everywhere(day, client):
    fix(day["Chrome"], project="Client A", category="Design")
    text, agg, _ = summarizer._build_context(DAY)
    assert "Subject: Client A" in text and "Design 10m" in text
    tasks, _ = summarizer._rule_based_tasks(DAY, agg, [])
    assert "Client A (Chrome)" in [t["text"] for t in tasks]
    md = summarizer.generate_report(DAY, prefer_ai=False)["markdown"]
    assert "Client A" in md and "**Design**" in md
    d = _today(client)
    assert "Client A" in [p["project"] for p in d["projects"]]
    assert ("Client A", "Design") in [(t["project"], t["category"]) for t in d["timeline"]]


def test_not_work_leaves_the_work_lists_but_not_the_time(day, client):
    before = _today(client)["total"]
    fix(day["Chrome"], is_work=False)
    text, agg, _ = summarizer._build_context(DAY)
    assert "App: Chrome" not in text
    assert not [t for t in summarizer._rule_based_tasks(DAY, agg, [])[0] if "Board" in t["text"]]
    d = _today(client)
    assert d["total"] == before == 1200
    assert "Board" not in [p["project"] for p in d["projects"]]
    assert client.get("/api/report/" + DAY).get_json()["stats"]["projects"] == 1


def test_leisure_marked_as_work_is_listed(day):
    fix(day["Chrome"], category="Leisure", is_work=True)
    assert "App: Chrome" in summarizer._build_context(DAY)[0]


def test_away_marked_as_work_moves_from_break_to_active(day):
    fix(day["(idle)"], project="Client A", is_work=True)
    agg = summarizer._aggregate(DAY)
    assert (agg["total"], agg["idle"]) == (2100, 0)
    assert "(idle)" not in agg["by_app"] and "Idle" not in agg["by_cat"]


def test_research_subject_follows_the_correction(day):
    def lines():
        return [t["text"] for t in summarizer._rule_based_tasks(
            DAY, summarizer._aggregate(DAY), [])[0]]
    assert any(t.startswith("Learning: Blender") for t in lines())
    fix(day["Firefox"], project="Car")
    assert any(t.startswith("Car — research") for t in lines())
    fix(day["Firefox"], project=None)
    assert any(t.startswith("Learning: Blender") for t in lines())


def test_live_entry_follows_rules(client, monkeypatch):
    rules.add_rule({"app": "Discord"}, {"project": "Client A", "is_work": True}, None, 1.0)
    live = {"app": "Discord", "title": "x", "category": "Communication", "project": None,
            "is_idle": False, "url": None, "topic": None, "start_ts": 0, "elapsed": 90}
    monkeypatch.setattr(summarizer.tracker, "live_session", lambda: live)
    d = client.get("/api/today").get_json()
    assert d["projects"][0]["project"] == "Client A"
    assert d["timeline"][0]["project"] == "Client A" and d["timeline"][0]["end"] == "now"


def test_notice_when_a_day_changed_after_its_report(day, client):
    get = lambda: client.get("/api/report/" + DAY).get_json()["changed_since_report"]
    assert get() is False                                   # no report at all
    summarizer.generate_report(DAY, prefer_ai=False)
    assert get() is False
    rules.add_correction(DAY, [day["Chrome"]], {"project": "Z"}, datetime.now().timestamp() + 1)
    assert get() is True


def test_updating_the_report_clears_the_notice(day, client):
    summarizer.generate_report(DAY, prefer_ai=False)
    import time
    time.sleep(0.02)
    rules.add_correction(DAY, [day["Chrome"]], {"project": "Z"}, time.time())
    assert client.get("/api/report/" + DAY).get_json()["changed_since_report"] is True
    time.sleep(0.02)
    r = client.post("/api/report/generate", json={"day": DAY}).get_json()
    assert r["changed_since_report"] is False


def test_a_correction_made_while_the_ai_is_writing_is_noticed(day, client, monkeypatch):
    settings.set("ai_enabled", True)

    def slow(*a, **k):
        import time
        time.sleep(0.02)
        rules.add_correction(DAY, [day["Chrome"]], {"project": "Z"}, time.time())
        time.sleep(0.02)
        return "## Work Done\n1. Did it", "m"
    monkeypatch.setattr(llm, "chat", slow)
    summarizer.generate_report(DAY)
    assert client.get("/api/report/" + DAY).get_json()["changed_since_report"] is True


@pytest.mark.parametrize("source,category", [("path", "Documents"), ("carry", "Documents"),
                                             (None, "Coding")])
def test_a_project_survives_changing_the_category_to_research(source, category):
    database.add_activity(DAY, "Word", "Plan", category, "Client A", 3000, 3600, 0, source=source)
    entry = [r["id"] for r in database.get_activity(DAY) if r["app"] == "Word"][0]
    fix(entry, category="Research")
    agg = summarizer._aggregate(DAY)
    assert ("Word", "Client A", "Research", True) in agg["by_proj"]


def _ai_report(monkeypatch):
    settings.set("ai_enabled", True)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: ("## Work Done\n1. Wrote by AI", "m"))
    summarizer.generate_report(DAY)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: None)


@pytest.mark.parametrize("ai_on", [True, False])
def test_an_ai_report_is_not_replaced_by_a_simple_one_unasked(client, monkeypatch, ai_on):
    _ai_report(monkeypatch)
    settings.set("ai_enabled", ai_on)
    post = lambda **b: client.post("/api/report/generate", json={"day": DAY, **b}).get_json()
    r = post()
    assert r["kept_ai"] is True and r["tasks"][0]["text"] == "Wrote by AI"
    r = post(replace_ai=True)
    assert r["kept_ai"] is False and r["engine"] == "rule-based"
    assert post()["kept_ai"] is False                       # a simple one may be replaced
