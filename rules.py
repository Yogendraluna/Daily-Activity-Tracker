"""The user's corrections and rules, stored beside the recording.

A correction changes how some entries of one day are read; a rule does the same
for every entry that matches its conditions. Neither ever changes an `activity`
row, so all of it can be undone. effective.py works out the result.
"""
import json

import database
from applog import get_logger

_log = get_logger("rules")

MAX_NAME = 80
MAX_CONDITION = 200
CONDITIONS = ("app", "title_contains", "site", "detected_project")


class RuleError(ValueError):
    """Something that cannot be saved. The message is shown to the user."""


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------
def clean_changes(d):
    """Only what the user changed: `project` (None = no project), `category`
    and `is_work`. A missing key means "leave as detected"."""
    if not isinstance(d, dict) or not d:
        raise RuleError("Nothing was changed.")
    out = {}
    for key, value in d.items():
        if key == "project" and (value is None or isinstance(value, str)):
            out[key] = (value or "").strip()[:MAX_NAME] or None
        elif key == "category" and isinstance(value, str) and value.strip():
            out[key] = value.strip()[:MAX_NAME]
        elif key == "category":
            raise RuleError("Enter a category.")
        elif key == "is_work" and isinstance(value, bool):
            out[key] = value
        else:
            raise RuleError("That change is not possible.")
    return out


def clean_conditions(d):
    """All four conditions, None where unused. At least one must be filled in."""
    if not isinstance(d, dict) or not set(d) <= set(CONDITIONS):
        raise RuleError("That condition is not possible.")
    out = {}
    for key in CONDITIONS:
        value = d.get(key)
        if value is not None and not isinstance(value, str):
            raise RuleError("That condition is not possible.")
        out[key] = (value or "").strip()[:MAX_CONDITION] or None
    if not any(out.values()):
        raise RuleError("A rule needs at least one condition.")
    return out


def _check_ids(conn, day, ids):
    if (not isinstance(ids, list) or not ids
            or any(isinstance(i, bool) or not isinstance(i, int) for i in ids)):
        raise RuleError("Choose at least one entry.")
    known = {r["id"] for r in
             conn.execute("SELECT id FROM activity WHERE day=?", (day,))}
    ids = set(ids)
    if not ids <= known:
        raise RuleError("Some of those entries are no longer there. Reload the page.")
    return sorted(ids)


# ---------------------------------------------------------------------------
# Writing. The _add functions work inside the caller's transaction.
# ---------------------------------------------------------------------------
def _add_correction(conn, day, ids, changes, now):
    changes = clean_changes(changes)
    ids = _check_ids(conn, day, ids)
    cid = conn.execute(
        "INSERT INTO corrections(day, changes, created_ts) VALUES(?,?,?)",
        (day, json.dumps(changes), now)).lastrowid
    conn.executemany(
        "INSERT INTO correction_items(correction_id, activity_id) VALUES(?,?)",
        [(cid, i) for i in ids])
    return cid


def _add_rule(conn, conditions, changes, from_day, now):
    cond, changes = clean_conditions(conditions), clean_changes(changes)
    return conn.execute(
        "INSERT INTO rules(app, title_contains, site, detected_project, changes, "
        "from_day, created_ts, updated_ts) VALUES(?,?,?,?,?,?,?,?)",
        (*(cond[k] for k in CONDITIONS), json.dumps(changes), from_day, now, now)).lastrowid


def _undo_correction(conn, cid, now):
    conn.execute("UPDATE corrections SET undone_ts=? WHERE id=? AND undone_ts IS NULL",
                 (now, cid))


def _remove_rule(conn, rid, now):
    # updated_ts stays: it says when a stopped rule was stopped.
    conn.execute("UPDATE rules SET removed_ts=? WHERE id=? AND removed_ts IS NULL",
                 (now, rid))


def add_correction(day, activity_ids, changes, now):
    with database.get_conn() as conn:
        return _add_correction(conn, day, activity_ids, changes, now)


def add_rule(conditions, changes, from_day, now):
    """`from_day` None applies the rule to all past days as well."""
    with database.get_conn() as conn:
        return _add_rule(conn, conditions, changes, from_day, now)


def save_correction_with_rule(day, ids, changes, conditions, from_day, now, replaces=None):
    """Both or neither. `conditions` None saves only the correction. `replaces`
    is an earlier correction this one takes the place of. If a rule
    already says exactly this, none is added and the rule id is None, so that
    undoing this save leaves the older rule alone."""
    with database.get_conn() as conn:
        cid = _add_correction(conn, day, ids, changes, now)
        if replaces is not None:
            _undo_correction(conn, replaces, now)
        if conditions is None:
            return cid, None
        cond, clean = clean_conditions(conditions), clean_changes(changes)
        for r in _read_rules(conn):
            if (not r["removed_ts"] and not r["until_day"] and r["changes"] == clean
                    and r["from_day"] == from_day
                    and all((r[k] or "").casefold() == (cond[k] or "").casefold()
                            for k in CONDITIONS)):
                return cid, None
        return cid, _add_rule(conn, cond, clean, from_day, now)


def undo_correction(cid, now):
    with database.get_conn() as conn:
        _undo_correction(conn, cid, now)


def undo_both(cid, rid, now):
    with database.get_conn() as conn:
        _undo_correction(conn, cid, now)
        if rid is not None:
            _remove_rule(conn, rid, now)


def reset_entries(day, activity_ids, now):
    """Take these entries out of every correction."""
    with database.get_conn() as conn:
        for i in _check_ids(conn, day, activity_ids):
            conn.execute(
                "UPDATE corrections SET reset_ts=? WHERE undone_ts IS NULL AND id IN "
                "(SELECT correction_id FROM correction_items WHERE activity_id=?)", (now, i))
            conn.execute("DELETE FROM correction_items WHERE activity_id=?", (i,))


def replace_rule(rid, conditions, changes, now):
    with database.get_conn() as conn:
        old = conn.execute("SELECT from_day FROM rules WHERE id=? AND removed_ts IS NULL "
                           "AND until_day IS NULL", (rid,)).fetchone()
        if old is None:
            raise RuleError("That rule is no longer there. Reload the page.")
        new = _add_rule(conn, conditions, changes, old["from_day"], now)
        _remove_rule(conn, rid, now)
        return new


def stop_rule(rid, today, now):
    """Earlier days keep the rule's result; it no longer applies from today."""
    with database.get_conn() as conn:
        conn.execute("UPDATE rules SET until_day=?, updated_ts=? WHERE id=? "
                     "AND removed_ts IS NULL AND until_day IS NULL", (today, now, rid))


def remove_rule(rid, now):
    """Every day goes back to how it was without the rule."""
    with database.get_conn() as conn:
        _remove_rule(conn, rid, now)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def corrections_for(day):
    """{activity id: [changes, oldest first]} of the corrections in force."""
    out = {}
    with database.get_conn() as conn:
        for r in conn.execute(
                "SELECT i.activity_id, c.changes FROM corrections c "
                "JOIN correction_items i ON i.correction_id = c.id "
                "WHERE c.day=? AND c.undone_ts IS NULL ORDER BY c.id", (day,)):
            out.setdefault(r["activity_id"], []).append(json.loads(r["changes"]))
    return out


def _read_rules(conn):
    out = []
    for r in conn.execute("SELECT * FROM rules ORDER BY id"):
        try:
            out.append({**dict(r), "changes": clean_changes(json.loads(r["changes"]))})
        except ValueError as e:
            _log.warning("ignoring unreadable rule %s: %s", r["id"], e)
    return out


def all_rules():
    """Every rule, including stopped and removed ones."""
    with database.get_conn() as conn:
        return _read_rules(conn)


def active_rules():
    """Rules that still apply to new entries."""
    return [r for r in all_rules() if not r["removed_ts"] and not r["until_day"]]


def all_changes():
    """[(changes, when)] of every correction and rule in force."""
    with database.get_conn() as conn:
        found = [(json.loads(r["changes"]), r["created_ts"]) for r in conn.execute(
            "SELECT changes, created_ts FROM corrections WHERE undone_ts IS NULL")]
        return found + [(r["changes"], r["created_ts"]) for r in _read_rules(conn)
                        if not r["removed_ts"]]


def corrections_changed(day, ts):
    """True if the corrections in force for `day` differ from those at `ts`."""
    with database.get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM corrections c WHERE day=:day AND ("
            "  (created_ts <= :ts AND (undone_ts > :ts OR reset_ts > :ts)) OR"
            "  (created_ts > :ts AND undone_ts IS NULL AND EXISTS"
            "     (SELECT 1 FROM correction_items WHERE correction_id = c.id)))"
            " LIMIT 1", {"day": day, "ts": ts}).fetchone() is not None


# ---------------------------------------------------------------------------
# The "reviewed" tick
# ---------------------------------------------------------------------------
def set_reviewed(day, on, now):
    with database.get_conn() as conn:
        if on:
            conn.execute("INSERT OR IGNORE INTO day_reviews(day, reviewed_ts) VALUES(?,?)",
                         (day, now))
        else:
            conn.execute("DELETE FROM day_reviews WHERE day=?", (day,))


def reviewed_ts(day):
    with database.get_conn() as conn:
        r = conn.execute("SELECT reviewed_ts FROM day_reviews WHERE day=?", (day,)).fetchone()
        return r["reviewed_ts"] if r else None
