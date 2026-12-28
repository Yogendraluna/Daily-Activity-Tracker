import random
from datetime import date, timedelta

import pytest

import database
import effective
import review
import rules
from config import IDLE_BREAK_CAP

DAY = "2026-12-10"


def _row(id=1, app="Chrome", title="Figma - board", category="Browser", project="Figma",
         idle=0, url=None, source=None):
    """One recorded row, as the database returns it."""
    return {"id": id, "day": DAY, "app": app, "title": title, "category": category,
            "project": project, "is_idle": idle, "url": url, "source": source,
            "topic": None, "path": None, "start_ts": 0, "end_ts": 60, "duration": 60}


def entry(start, seconds, **kw):
    """One effective row lasting `seconds` from `start`."""
    r = {**_row(id=start, **kw), "start_ts": start, "end_ts": start + seconds, "duration": seconds}
    return effective.apply([r], {}, [], DAY)[0]


def code(start, seconds, project="App", **kw):
    return entry(start, seconds, app="VS Code", category="Coding", project=project, **kw)


def test_seconds_always_add_up():
    rng = random.Random(7)
    rows, t = [], 0
    for _ in range(200):
        d = rng.randint(1, 900)
        idle = rng.random() < .1
        rows.append(entry(t, d, app=rng.choice("ABC"), idle=int(idle),
                          category=rng.choice(["Coding", "Browser", "Leisure"]),
                          project=rng.choice(["P", "Q", None])))
        t += d + rng.randint(0, 1500)
    out = review.blocks(rows)
    assert out["quick"]["entries"] and len(out["blocks"]) > 5
    assert sum(b["seconds"] for b in out["blocks"]) + out["quick"]["seconds"] == sum(
        r["duration"] for r in rows)
    ids = [i for b in out["blocks"] for i in b["ids"]] + [e["id"] for e in out["quick"]["items"]]
    assert sorted(ids) == sorted(r["id"] for r in rows)


def test_interleaved_apps_make_two_overlapping_blocks():
    rows = [code(0, 300), entry(300, 300, app="Discord"), code(600, 300),
            entry(900, 300, app="Discord")]
    b = review.blocks(rows)["blocks"]
    assert [(x["app"], x["start_ts"], x["end_ts"], x["seconds"], x["entries"]) for x in b] == [
        ("VS Code", 0, 900, 600, 2), ("Discord", 300, 1200, 600, 2)]


@pytest.mark.parametrize("gap,n", [(900, 1), (901, 2)])
def test_join_gap_boundary(gap, n):
    assert len(review.blocks([code(0, 300), code(300 + gap, 300)])["blocks"]) == n


def test_a_project_block_spans_apps_and_names_them_by_time():
    b = review.blocks([code(0, 200), entry(200, 500, app="Blender", category="3D / Modeling",
                                           project="App", source="path")])["blocks"]
    # Different categories are different kinds of work.
    assert [x["apps"] for x in b] == [["VS Code"], ["Blender"]]
    b = review.blocks([code(0, 200), entry(200, 500, app="Cursor", category="Coding",
                                           project="App")])["blocks"]
    assert [x["apps"] for x in b] == [["Cursor", "VS Code"]] and b[0]["app"] == "Cursor"


def test_browser_page_label_is_not_a_project():
    b = review.blocks([entry(0, 300, project="YouTube"), entry(300, 300, project="New Tab")])["blocks"]
    assert len(b) == 1 and b[0]["project"] is None


@pytest.mark.parametrize("r,expected", [
    (entry(0, 600), True), (entry(0, 599), False), (entry(0, 900, category="Leisure"), False),
    (entry(0, 900, app="(idle)", category="Idle", idle=1), False), (code(0, 900), False)])
def test_attention_rules(r, expected):
    out = review.blocks([r])
    assert out["blocks"][0]["attention"] is expected and out["attention"] == int(expected)


def test_choosing_no_project_ends_the_hint():
    r = {**_row(), "duration": 900, "end_ts": 900}
    fixed = effective.apply([r], {1: [{"project": None}]}, [], DAY)
    assert review.blocks(fixed)["attention"] == 0


def test_away_is_separate_and_capped_like_the_break_total():
    out = review.blocks([entry(0, 300, app="Discord", project=None),
                         entry(300, IDLE_BREAK_CAP + 500, app="(idle)", category="Idle",
                               project=None, idle=1)])["blocks"]
    assert [(b["is_idle"], b["seconds"]) for b in out] == [(False, 300), (True, IDLE_BREAK_CAP)]


def test_corrected_blocks_say_so():
    rows = effective.apply([{**_row(id=i), "duration": 200, "start_ts": i, "end_ts": i + 200}
                            for i in (1, 2)], {2: [{"project": "A"}], 1: [{"project": "A"}]}, [], DAY)
    assert review.blocks(rows)["blocks"][0]["origin"] == "correction"


def test_empty_day():
    assert review.blocks([]) == {"blocks": [], "attention": 0,
                                 "quick": {"seconds": 0, "entries": 0, "items": []}}


@pytest.mark.parametrize("kw,expected", [
    (dict(app="Blender", category="3D / Modeling", project="Car", source="path"), {"detected_project": "Car"}),
    (dict(app="Blender", category="3D / Modeling", project="Car", source="carry"), {"detected_project": "Car"}),
    (dict(app="Google Chrome", url="https://www.figma.com/x"), {"site": "figma.com"}),
    (dict(app="Firefox", title="Board - Figma — Mozilla Firefox"),
     {"app": "Firefox", "title_contains": "Board - Figma"}),
    (dict(app="Firefox", title=""), {"app": "Firefox"}),
    (dict(app="Discord", category="Communication", project=None), {"app": "Discord"}),
    (dict(app="(idle)", category="Idle", project=None, idle=1), {})])
def test_suggest(kw, expected):
    assert review.suggest(entry(0, 60, **kw)) == expected


def test_suggestion_ignores_the_correction_itself():
    r = effective.apply([_row(app="Blender", category="3D / Modeling", project="Car", source="path")],
                        {1: [{"project": "Other"}]}, [], DAY)[0]
    assert review.suggest(r) == {"detected_project": "Car"}
    away = effective.apply([_row(app="(idle)", category="Idle", project=None, idle=1)],
                           {1: [{"is_work": True}]}, [], DAY)[0]
    assert review.suggest(away) == {}


def test_count_matches():
    database.init_db()
    today = date(2026, 12, 28)
    for back, idle in ((0, 0), (29, 0), (30, 0), (1, 1)):
        day = (today - timedelta(days=back)).isoformat()
        database.add_activity(day, "Chrome", "Figma", "Browser", None, 0, 60, idle)
    assert review.count_matches({"app": "chrome", "title_contains": "FIG"}, today.isoformat()) == 2
    with pytest.raises(rules.RuleError):
        review.count_matches({"app": " "}, today.isoformat())


def test_names_offered():
    database.init_db()
    add = lambda t, app, cat, proj, **k: database.add_activity(DAY, app, "t", cat, proj, t, t + 60, 0, **k)
    add(0, "VS Code", "Coding", "Old")
    add(100, "Chrome", "Browser", "YouTube")
    add(200, "Blender", "3D / Modeling", "New", source="path")
    database.add_activity(DAY, "(idle)", "", "Idle", None, 300, 360, 1)
    i = database.get_activity(DAY)[0]["id"]
    rules.add_correction(DAY, [i], {"project": "Client A", "category": "Admin"}, 1000)
    rules.add_correction(DAY, [i], {"project": "old"}, 1)
    assert review.project_names() == ["Client A", "New", "Old"]
    assert review.category_names() == ["Admin", "3D / Modeling", "Browser", "Coding"]


def test_away_marked_as_work_needs_no_look():
    away = {**_row(app="(idle)", title="", category="Idle", project=None, idle=1),
            "end_ts": 1800, "duration": 1800}
    assert review.blocks(effective.apply([away], {1: [{"is_work": True}]}, [], DAY))["attention"] == 0


def test_work_follows_only_when_it_does_for_every_entry():
    rows = [{**_row(id=i), "start_ts": i, "end_ts": i + 200, "duration": 200} for i in (1, 2)]
    out = review.blocks(effective.apply(rows, {1: [{"is_work": True}]}, [], DAY))["blocks"]
    assert len(out) == 1 and out[0]["work_follows"] is False
