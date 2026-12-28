"""Corrections and rules are stored beside the recording, never in it."""
import pytest

import database
import rules

DAY, OTHER = "2026-12-10", "2026-12-11"


@pytest.fixture(autouse=True)
def ids():
    database.init_db()
    for day in (DAY, DAY, DAY, OTHER):
        database.add_activity(day, "Chrome", "Figma", "Browser", "Figma", 100, 200, 0)
    with database.get_conn() as conn:
        return [r["id"] for r in conn.execute("SELECT id FROM activity ORDER BY id")]


def _dump(table="activity"):
    with database.get_conn() as conn:
        return [tuple(r) for r in conn.execute(f"SELECT * FROM {table}")]


def _nothing_saved():
    return not (_dump("corrections") or _dump("correction_items") or _dump("rules"))


def test_activity_rows_never_change(ids):
    before = _dump()
    c = rules.add_correction(DAY, ids[:2], {"project": "A"}, 1.0)
    rules.undo_correction(c, 2.0)
    rules.add_correction(DAY, ids[:2], {"category": "B"}, 3.0)
    rules.reset_entries(DAY, ids[:1], 4.0)
    r = rules.add_rule({"app": "Chrome"}, {"is_work": False}, None, 5.0)
    r = rules.replace_rule(r, {"app": "Edge"}, {"is_work": True}, 6.0)
    rules.stop_rule(r, DAY, 7.0)
    rules.remove_rule(r, 8.0)
    c, r = rules.save_correction_with_rule(DAY, ids[:1], {"project": "Z"}, {"app": "x"}, DAY, 9.0)
    rules.undo_both(c, r, 10.0)
    rules.set_reviewed(DAY, True, 11.0)
    assert _dump() == before


def test_ids_from_another_day_refused_whole(ids):
    with pytest.raises(rules.RuleError):
        rules.add_correction(DAY, [ids[0], ids[3]], {"project": "A"}, 1.0)
    assert _nothing_saved()


@pytest.mark.parametrize("bad", [[], [9999], "1", None, [True], ["x"], [1.5]])
def test_missing_id_refused(bad):
    with pytest.raises(rules.RuleError):
        rules.add_correction(DAY, bad, {"project": "A"}, 1.0)
    assert _nothing_saved()


def test_correcting_and_rule_is_all_or_nothing(ids):
    with pytest.raises(rules.RuleError):
        rules.save_correction_with_rule(DAY, ids[:1], {"project": "A"}, {"app": " "}, DAY, 1.0)
    assert _nothing_saved()


def test_no_project_is_kept_distinct_from_unchanged(ids):
    rules.add_correction(DAY, ids[:1], {"project": None}, 1.0)
    rules.add_correction(DAY, ids[:1], {"category": "Admin"}, 2.0)
    assert rules.corrections_for(DAY) == {ids[0]: [{"project": None}, {"category": "Admin"}]}


def test_undo_and_reset(ids):
    a = rules.add_correction(DAY, ids[:3], {"project": "A"}, 1.0)
    rules.add_correction(DAY, ids[:3], {"project": "B"}, 2.0)
    rules.undo_correction(a, 3.0)
    rules.reset_entries(DAY, ids[1:3], 4.0)
    assert rules.corrections_for(DAY) == {ids[0]: [{"project": "B"}]}


@pytest.mark.parametrize("changes", [
    {}, None, [], {"nope": 1}, {"category": " "}, {"category": None}, {"is_work": 1},
    {"project": 5}, {"project": "A", "title": "x"}])
def test_bad_changes_refused(changes):
    with pytest.raises(rules.RuleError):
        rules.clean_changes(changes)


def test_changes_are_trimmed():
    assert rules.clean_changes({"project": "  " + "x" * 200, "category": " Design "}) == {
        "project": "x" * 80, "category": "Design"}
    assert rules.clean_changes({"project": " "}) == {"project": None}


@pytest.mark.parametrize("cond", [{}, None, {"app": "", "title_contains": "  "},
                                  {"app": 3}, {"exe": "x"}])
def test_rule_needs_a_condition(cond):
    with pytest.raises(rules.RuleError):
        rules.add_rule(cond, {"project": "A"}, None, 1.0)
    assert _nothing_saved()


def test_replace_keeps_from_day():
    r = rules.add_rule({"app": "Chrome"}, {"project": "A"}, DAY, 1.0)
    new = rules.replace_rule(r, {"site": "figma.com"}, {"project": "B"}, 2.0)
    active = rules.active_rules()
    assert [x["id"] for x in active] == [new]
    assert (active[0]["from_day"], active[0]["app"], active[0]["site"],
            active[0]["changes"]) == (DAY, None, "figma.com", {"project": "B"})
    with pytest.raises(rules.RuleError):
        rules.replace_rule(r, {"app": "x"}, {"project": "B"}, 3.0)      # already gone
    with pytest.raises(rules.RuleError):
        rules.replace_rule(new, {}, {"project": "B"}, 3.0)
    assert [x["id"] for x in rules.active_rules()] == [new]


def test_stopped_and_removed_rules_leave_the_list():
    a = rules.add_rule({"app": "A"}, {"project": "A"}, None, 1.0)
    b = rules.add_rule({"app": "B"}, {"project": "B"}, None, 1.0)
    rules.stop_rule(a, DAY, 2.0)
    rules.remove_rule(b, 2.0)
    assert rules.active_rules() == []
    got = {r["id"]: r for r in rules.all_rules()}
    assert got[a]["until_day"] == DAY and got[b]["removed_ts"] == 2.0


def test_an_unreadable_rule_is_skipped():
    rules.add_rule({"app": "A"}, {"project": "A"}, None, 1.0)
    with database.get_conn() as conn:
        conn.execute("INSERT INTO rules(app, changes, created_ts, updated_ts) VALUES('B','{oops',1,1)")
    assert [r["app"] for r in rules.all_rules()] == ["A"]


def test_undo_both(ids):
    c, r = rules.save_correction_with_rule(DAY, ids[:1], {"project": "A"}, {"app": "Chrome"}, None, 1.0)
    rules.undo_both(c, r, 2.0)
    assert rules.corrections_for(DAY) == {} and rules.active_rules() == []


def test_reviewed_tick():
    assert rules.reviewed_ts(DAY) is None
    rules.set_reviewed(DAY, True, 5.0)
    rules.set_reviewed(DAY, True, 6.0)
    assert rules.reviewed_ts(DAY) == 5.0
    rules.set_reviewed(DAY, False, 7.0)
    assert rules.reviewed_ts(DAY) is None


def test_clear_day_removes_corrections_and_tick_but_not_rules(ids):
    rules.save_correction_with_rule(DAY, ids[:1], {"project": "A"}, {"app": "Chrome"}, None, 1.0)
    rules.add_correction(OTHER, ids[3:], {"project": "B"}, 1.0)
    rules.set_reviewed(DAY, True, 1.0)
    database.clear_day(DAY)
    assert rules.corrections_for(DAY) == {} and rules.reviewed_ts(DAY) is None
    assert len(_dump("corrections")) == len(_dump("correction_items")) == 1
    assert len(rules.active_rules()) == 1
