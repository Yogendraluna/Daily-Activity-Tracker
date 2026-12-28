"""Aggregation keeps research, learning, leisure and plain browsing apart."""
from datetime import datetime

import pytest

import database
import summarizer

TODAY = datetime.now().strftime("%Y-%m-%d")


def _row(app="Firefox", project=None, category="Browser", duration=600,
         title="", url="", topic=None, source=None, is_idle=0):
    return {"app": app, "project": project, "category": category,
            "duration": duration, "title": title, "url": url,
            "topic": topic, "source": source, "is_idle": is_idle}


@pytest.fixture(autouse=True)
def _db():
    database.init_db()


def _agg(monkeypatch, rows, live=None, day="1999-01-01"):
    monkeypatch.setattr(database, "get_activity", lambda d: rows)
    monkeypatch.setattr(summarizer.tracker, "live_session", lambda: live)
    return summarizer._aggregate(day)


def test_leisure_and_plain_youtube_rows_do_not_overwrite_each_other(monkeypatch):
    agg = _agg(monkeypatch, [
        _row(project="YouTube", category="Leisure", duration=600, title="Funny cats"),
        _row(project="YouTube", category="Browser", duration=300, title="Inbox"),
    ])
    assert agg["by_proj"] == {("Firefox", "YouTube", "Leisure", False): 600,
                              ("Firefox", "YouTube", "Browser", True): 300}
    work = [k for k in agg["by_proj"] if k[3]]
    assert work == [("Firefox", "YouTube", "Browser", True)]


def test_learning_is_grouped_by_topic(monkeypatch):
    agg = _agg(monkeypatch, [
        _row(project="YouTube", category="Research", duration=1200,
             topic="Unreal Engine", source="learning", title="UE5 basics"),
        _row(project="YouTube", category="Research", duration=600,
             topic="Unreal Engine", source="learning", title="UE5 lighting"),
    ])
    assert agg["by_proj"] == {("Firefox", "Learning: Unreal Engine", "Research", True): 1800}


def test_live_research_session_uses_the_same_key(monkeypatch):
    live = {"app": "Firefox", "title": "Blender donut", "category": "Research",
            "project": None, "is_idle": False, "url": "", "topic": "Blender",
            "start_ts": 0, "elapsed": 90}
    agg = _agg(monkeypatch, [], live=live, day=TODAY)
    assert agg["by_proj"] == {("Firefox", "Learning: Blender", "Research", True): 90}


def test_live_research_on_a_site_is_learning_not_the_site(monkeypatch):
    """The live session has no `source` and its project is still the site."""
    live = {"app": "Firefox", "title": "Tutorial", "category": "Research",
            "project": "YouTube", "is_idle": False, "url": "", "topic": "Blender",
            "start_ts": 0, "elapsed": 90}
    agg = _agg(monkeypatch, [], live=live, day=TODAY)
    assert list(agg["by_proj"]) == [("Firefox", "Learning: Blender", "Research", True)]


def test_research_linked_to_a_project_is_keyed_by_the_project(monkeypatch):
    agg = _agg(monkeypatch, [_row(project="Beetle Car", category="Research",
                                  source="research", topic="Car rigging",
                                  duration=300, title="Rig tutorial")])
    assert list(agg["by_proj"]) == [("Firefox", "Beetle Car", "Research", True)]


def test_historic_rows_without_topic_aggregate(monkeypatch):
    rows = [
        {"app": "Steam", "project": None, "category": "Other", "duration": 100,
         "title": "A game", "url": None, "is_idle": 0},
        _row(app="Steam", project=None, category="Other", duration=50,
             title="A game", topic=None, source=None),
        _row(app="Firefox", project=None, category=None, duration=20),
        _row(app="Firefox", project=None, category="Research", duration=30,
             topic=None, source=None),
    ]
    agg = _agg(monkeypatch, rows)
    assert agg["by_proj"][("Steam", "General", "Other", True)] == 150
    assert agg["by_proj"][("Firefox", "General", "Other", True)] == 20
    assert agg["by_proj"][("Firefox", "Learning: General", "Research", True)] == 30
    assert agg["total"] == 200


def test_proj_cat_is_gone(monkeypatch):
    assert "proj_cat" not in _agg(monkeypatch, [_row()])


def _rows_for_text():
    return [
        _row(project="Beetle Car", category="Research", source="research",
             topic="Car rigging", duration=900, title="Rig A", url="https://x/a"),
        _row(project="Beetle Car", category="Research", source="research",
             topic="Car rigging", duration=300, title="Rig B", url="https://x/b"),
        _row(project="YouTube", category="Research", source="learning",
             topic="Unreal Engine", duration=1800, title="UE5 one"),
        _row(project="YouTube", category="Research", source="learning",
             topic="Unreal Engine", duration=1800, title="UE5 two"),
        _row(project="YouTube", category="Research", source="learning",
             topic="Unreal Engine", duration=1800, title="UE5 three"),
        _row(project="YouTube", category="Research", source="learning",
             topic="Unreal Engine", duration=1800, title="UE5 four"),
        _row(project=None, category="YouTube Channel", duration=900,
             title="Studio upload"),
        _row(project="YouTube", category="Leisure", duration=3600,
             title="Funny cats"),
    ]


def test_context_labels_linked_research_and_learning(monkeypatch):
    monkeypatch.setattr(database, "get_activity", lambda d: _rows_for_text())
    monkeypatch.setattr(summarizer.tracker, "live_session", lambda: None)
    monkeypatch.setattr(summarizer, "get_todos", lambda d: [])
    text, _, _ = summarizer._build_context("1999-01-01")
    assert "RESEARCH for this project" in text
    line = next(l for l in text.splitlines() if "RESEARCH for this project" in l)
    assert "Beetle Car" in line
    assert "Learning: Unreal Engine" in text
    titles = next(l for l in text.splitlines()
                  if l.strip().startswith("titles:") and "UE5" in l)
    assert titles.count("UE5") == 3          # up to three titles
    assert "YouTube channel" in text
    assert "Funny cats" not in text          # leisure stays out


def test_rule_based_lists_learning_and_channel(monkeypatch):
    monkeypatch.setattr(database, "get_activity", lambda d: _rows_for_text())
    monkeypatch.setattr(summarizer.tracker, "live_session", lambda: None)
    agg = summarizer._aggregate("1999-01-01")
    tasks, _ = summarizer._rule_based_tasks("1999-01-01", agg, [])
    texts = [t["text"] for t in tasks]
    joined = " ".join(texts)
    assert "Learning: Unreal Engine" in joined
    assert "YouTube channel" in joined
    assert "Beetle Car — research (2 videos/pages)" in joined
    assert "Funny cats" not in joined and "Leisure" not in joined
