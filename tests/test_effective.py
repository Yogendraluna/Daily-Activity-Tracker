import pytest

import database
import effective
import rules

DAY = "2026-12-10"


def row(id=1, app="Chrome", title="Figma - board", category="Browser", project="Figma",
        idle=0, url=None, source=None, day=DAY):
    return {"id": id, "day": day, "app": app, "title": title, "category": category,
            "project": project, "is_idle": idle, "url": url, "source": source,
            "topic": None, "path": None, "start_ts": 0, "end_ts": 60, "duration": 60}


def rule(changes, id=1, from_day=None, until_day=None, created=1.0, **cond):
    base = dict(app=None, title_contains=None, site=None, detected_project=None)
    return {**base, **cond, "id": id, "changes": changes, "from_day": from_day,
            "until_day": until_day, "created_ts": created, "updated_ts": created,
            "removed_ts": None}


def one(r, corrections=(), rule_list=()):
    return effective.apply([r], {r["id"]: list(corrections)}, list(rule_list), DAY)[0]


def test_nothing_applied():
    r = one(row())
    assert (r["project"], r["category"], r["is_work"], r["rule_id"]) == ("Figma", "Browser", True, None)
    assert set(r["origin"].values()) == {"detected"}
    assert one(row(category="Leisure"))["is_work"] is False
    assert one(row(app="(idle)", category="Idle", idle=1))["is_work"] is False


def test_correction_beats_rule_beats_detected():
    r = one(row(), [{"project": "C"}], [rule({"project": "R", "category": "Design"}, app="chrome")])
    assert (r["project"], r["category"]) == ("C", "Design")
    assert r["origin"] == {"project": "correction", "category": "rule", "is_work": "rule"}
    assert r["detected"] == {"project": "Figma", "category": "Browser", "source": None}
    assert (r["source"], r["rule_id"]) == ("correction", 1)


def test_newer_correction_only_overrides_what_it_sets():
    r = one(row(), [{"project": "A", "category": "X"}, {"category": "Admin"}])
    assert (r["project"], r["category"]) == ("A", "Admin")


def test_correction_can_clear_a_rules_project():
    r = one(row(), [{"project": None}], [rule({"project": "R"}, app="Chrome")])
    assert r["project"] is None and r["origin"]["project"] == "correction"


def test_most_conditions_wins_then_newest():
    broad_new = rule({"project": "broad"}, id=3, created=9.0, app="Chrome")
    narrow = rule({"project": "narrow"}, id=1, app="Chrome", title_contains="figma")
    assert effective.winning_rules(row(), [broad_new, narrow], DAY)["project"]["id"] == 1
    old = rule({"project": "old"}, id=2, app="Chrome")
    assert effective.winning_rules(row(), [broad_new, old], DAY)["project"]["id"] == 3
    tie = rule({"project": "tie"}, id=4, created=9.0, app="Chrome")
    assert effective.winning_rules(row(), [tie, broad_new], DAY)["project"]["id"] == 4


def test_rules_do_not_trigger_each_other():
    r = one(row(), (), [rule({"project": "X"}, id=1, app="Chrome"),
                        rule({"category": "Y"}, id=2, app="Chrome", detected_project="X")])
    assert (r["project"], r["category"]) == ("X", "Browser")


def test_rule_dates():
    r = rule({"project": "X"}, from_day="2026-12-10", until_day="2026-12-20", app="Chrome")
    got = [effective.matches(r, row(), d) for d in
           ("2026-12-09", "2026-12-10", "2026-12-19", "2026-12-20")]
    assert got == [False, True, True, False]


def test_site_is_matched_without_www_or_path():
    r = rule({"project": "X"}, site="figma.com")
    assert effective.matches(r, row(url="https://www.Figma.com/file/1"), DAY)
    assert not effective.matches(r, row(url="https://notfigma.com/"), DAY)
    assert not effective.matches(r, row(url=None), DAY)
    assert not effective.matches(r, row(url="http://[bad"), DAY)


def test_changed_category_decides_work_unless_set():
    assert one(row(category="Leisure"), [{"category": "Design"}])["is_work"] is True
    assert one(row(category="Leisure"), [{"category": "Design", "is_work": False}])["is_work"] is False
    assert one(row(), [{"category": "Leisure"}])["is_work"] is False


def test_away_marked_as_work_becomes_active():
    away = row(app="(idle)", title="", category="Idle", project=None, idle=1)
    r = one(away, [{"project": "Client", "is_work": True}])
    assert (r["is_idle"], r["is_work"], r["project"]) == (0, True, "Client")
    assert (r["app"], r["category"]) == ("Away from PC", "Other")
    r = one(away, [{"project": "Client"}])
    assert (r["is_idle"], r["is_work"], r["app"]) == (1, False, "(idle)")


def test_rules_never_touch_away():
    away = row(app="(idle)", title="", category="Idle", project=None, idle=1)
    r = one(away, (), [rule({"is_work": True}, app="(idle)")])
    assert r["is_idle"] == 1 and r["rule_id"] is None


@pytest.mark.parametrize("text,near", [
    ("100% done", "100 done"), ("<b>Hi</b>", "bHi/b"), ("O'Neil \"x\"", "ONeil x"),
    ("🌴 pics", "pics"), ("a_b", "a-b"), ("a.c", "abc")])
def test_title_text_is_matched_literally(text, near):
    r = rule({"project": "X"}, title_contains=text.upper())
    assert effective.matches(r, row(title=f"-- {text} --"), DAY)
    assert not effective.matches(r, row(title=f"-- {near} --"), DAY)


def test_input_rows_are_not_modified():
    r = row()
    one(r, [{"project": "A"}])
    assert r == row()


def test_live_row_uses_rules_only(monkeypatch):
    monkeypatch.setattr(rules, "all_rules", lambda: [rule({"project": "X"}, app="Chrome")])
    live = {"app": "Chrome", "title": "t", "category": "Browser", "project": None,
            "is_idle": False, "url": None, "topic": None, "start_ts": 1, "elapsed": 5}
    r = effective.live_row(live, DAY)
    assert (r["project"], r["is_work"], r["elapsed"]) == ("X", True, 5)


@pytest.mark.parametrize("r,real", [
    (row(category="Coding", project="App", source="title"), True),
    (row(category="Coding", project=None), False),
    (row(project="YouTube", source="title"), False),
    (row(category="Research", project="Car", source="research"), True),
    (row(project="Car", source="path"), True)])
def test_browser_page_label_is_not_a_project(r, real):
    assert effective.has_real_project(one(r)) is real


def test_corrected_project_is_real_and_cleared_is_not():
    assert effective.has_real_project(one(row(), [{"project": "A"}]))
    assert not effective.has_real_project(one(row(category="Coding"), [{"project": None}]))


# -- against the database ------------------------------------------------------
@pytest.fixture
def entry():
    database.init_db()
    database.add_activity(DAY, "Chrome", "Figma", "Browser", "Figma", 0, 60, 0)
    return database.get_activity(DAY)[0]["id"]


def test_day_rows(entry):
    rules.add_correction(DAY, [entry], {"project": "A"}, 1.0)
    assert effective.day_rows(DAY)[0]["project"] == "A"


@pytest.mark.parametrize("broken", ["winning_rules", "rules.all_rules", "rules.corrections_for"])
def test_failure_returns_detected_values(entry, monkeypatch, broken):
    rules.add_rule({"app": "Chrome"}, {"project": "X"}, None, 1.0)

    def boom(*a, **k):
        raise RuntimeError("bad rule")
    monkeypatch.setattr("effective." + broken, boom)
    r = effective.day_rows(DAY)[0]
    assert (r["project"], r["is_work"], r["origin"]["project"]) == ("Figma", True, "detected")
    live = {"app": "Chrome", "title": "", "category": "Browser", "project": "P", "is_idle": False}
    if broken != "rules.corrections_for":
        assert effective.live_row(live, DAY)["project"] == "P"


def test_changed_since(entry):
    changed = lambda ts: effective.changed_since(DAY, ts)
    assert not changed(0)
    c = rules.add_correction(DAY, [entry], {"project": "A"}, 10)
    assert changed(5) and not changed(10)
    rules.undo_correction(c, 20)
    assert changed(15) and not changed(5)               # added and undone: no difference
    rules.add_correction(DAY, [entry], {"project": "A"}, 30)
    rules.reset_entries(DAY, [entry], 40)
    assert changed(35) and not changed(25)
    rules.add_rule({"app": "Other"}, {"project": "B"}, None, 50)
    rules.add_rule({"app": "Chrome"}, {"project": "B"}, "2026-12-11", 50)
    assert not changed(45)                              # neither touches this day
    r = rules.add_rule({"app": "Chrome"}, {"project": "B"}, None, 60)
    assert changed(55) and not changed(60)
    rules.stop_rule(r, "2026-12-11", 70)
    assert not changed(65)                              # this day keeps the rule
    rules.remove_rule(r, 80)
    assert changed(75) and not changed(55)
    r = rules.add_rule({"app": "Chrome"}, {"project": "B"}, None, 90)
    rules.stop_rule(r, DAY, 100)
    assert changed(95)


def test_removing_a_stopped_rule_does_not_touch_days_after_it_stopped(entry):
    r = rules.add_rule({"app": "Chrome"}, {"project": "B"}, None, 10)
    rules.stop_rule(r, DAY, 20)
    rules.remove_rule(r, 40)
    assert not effective.changed_since(DAY, 30)


def test_two_rules_that_set_different_things_both_apply():
    project = rule({"project": "Client A"}, id=1, created=1.0, app="Chrome")
    category = rule({"category": "Meetings"}, id=2, created=9.0, app="Chrome")
    r = one(row(), (), [project, category])
    assert (r["project"], r["category"], r["rule_id"]) == ("Client A", "Meetings", 1)
    # For the same thing, the most specific still wins, then the newest.
    narrow = rule({"category": "Design"}, id=3, app="Chrome", title_contains="figma")
    r = one(row(), (), [project, category, narrow])
    assert (r["project"], r["category"]) == ("Client A", "Design")
