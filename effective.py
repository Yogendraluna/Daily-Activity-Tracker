"""The corrected day: recorded entries with the user's corrections and rules
applied. This is the only source for anything shown or reported.

For each of project, category and is_work the first of these that sets it wins:
the newest correction, the winning rule for it, what the tracker detected. The tracker
itself keeps using detected values, so a correction never changes how later
time is recorded.
"""
from urllib.parse import urlparse

import database
import rules
from applog import get_logger
from classifier import AUTHORING_CATEGORIES, is_work_category

_log = get_logger("effective")

FIELDS = ("project", "category", "is_work")


def site_of(url):
    """Host name of an address without "www.", or None."""
    try:
        host = (urlparse(url or "").hostname or "").casefold()
    except ValueError:
        return None
    return host.removeprefix("www.") or None


def _in_dates(rule, day):
    return ((rule["from_day"] is None or day >= rule["from_day"])
            and (rule["until_day"] is None or day < rule["until_day"]))


def matches_conditions(cond, row):
    """True if a recorded row meets every condition. Text is compared
    literally, ignoring case. Away time never matches."""
    if row["is_idle"]:
        return False
    same = lambda a, b: (a or "").casefold() == b.casefold()
    return ((not cond["app"] or same(row["app"], cond["app"]))
            and (not cond["title_contains"]
                 or cond["title_contains"].casefold() in (row["title"] or "").casefold())
            and (not cond["site"] or same(site_of(row.get("url")),
                                          cond["site"].casefold().removeprefix("www.")))
            and (not cond["detected_project"]
                 or same(row["project"], cond["detected_project"])))


def matches(rule, row, day):
    return _in_dates(rule, day) and matches_conditions(rule, row)


def winning_rules(row, rule_list, day):
    """{field: rule}: for each field the matching rule that sets it, the one
    with the most conditions first, then the newest. Choosing per field lets a
    rule for the category leave another rule's project alone."""
    hits = sorted((r for r in rule_list if matches(r, row, day)), key=lambda r: (
        sum(bool(r[k]) for k in rules.CONDITIONS), r["created_ts"], r["id"]))
    return {key: r for r in hits for key in r["changes"]}


def _one(row, corrections, won):
    values = {"project": row["project"], "category": row["category"]}
    origin = dict.fromkeys(FIELDS, "detected")
    layers = [("rule", {key: r["changes"][key] for key, r in won.items()})]
    layers += [("correction", c) for c in corrections]
    for name, changes in layers:            # later layers win
        for key, value in changes.items():
            values[key], origin[key] = value, name
    out = {**row, "project": values["project"], "category": values["category"],
           # The rule to point the user to; the project matters most.
           "rule_id": next((won[f]["id"] for f in FIELDS if f in won), None), "origin": origin,
           "work_follows": "is_work" not in values and not row["is_idle"],
           "detected": {"project": row["project"], "category": row["category"],
                        "source": row.get("source")}}
    if origin["project"] != "detected":
        out["source"] = origin["project"]
    if row["is_idle"]:
        # Only marking it as work turns away time into active time.
        out["is_work"] = values.get("is_work") is True
        if out["is_work"]:
            out["is_idle"] = 0
            out["app"] = "Away from PC"
            if origin["category"] == "detected":
                out["category"] = "Other"
    elif "is_work" in values:
        out["is_work"] = values["is_work"]
    else:
        out["is_work"] = is_work_category(values["category"])
        origin["is_work"] = origin["category"]
    return out


def apply(rows, corrections, rule_list, day):
    """`rows` with corrections and rules applied. Pure; returns new dicts."""
    return [_one(r, corrections.get(r.get("id"), ()),
                 winning_rules(r, rule_list, day) if rule_list else {})
            for r in rows]


def _in_force():
    return [r for r in rules.all_rules() if not r["removed_ts"]]


def day_rows(day):
    """The day's entries as they should be shown. A failure here must never
    hide a day: the detected values are shown instead."""
    rows = database.get_activity(day)
    try:
        return apply(rows, rules.corrections_for(day), _in_force(), day)
    except Exception:
        _log.exception("could not apply corrections to %s; showing it as recorded", day)
        return apply(rows, {}, [], day)


def live_row(live, day):
    """The entry in progress, with rules applied. It has no id yet, so it
    cannot have corrections."""
    try:
        return apply([live], {}, _in_force(), day)[0]
    except Exception:
        _log.exception("could not apply rules to the current entry")
        return apply([live], {}, [], day)[0]


def has_real_project(row):
    """Whether `project` names actual work. For browsers and many other apps
    the detected one is only a page or window name."""
    if not row["project"]:
        return False
    return (row["origin"]["project"] != "detected"
            or row.get("source") in ("path", "carry", "research")
            or row["detected"]["category"] in AUTHORING_CATEGORIES)


def changed_since(day, ts):
    """Whether `day` reads differently now than it did at `ts` because of a
    correction or rule."""
    if rules.corrections_changed(day, ts):
        return True
    differ = []
    for r in rules.all_rules():
        then = (r["created_ts"] <= ts and not (r["removed_ts"] and r["removed_ts"] <= ts)
                and _in_dates({**r, "until_day": None}
                              if r["until_day"] and r["updated_ts"] > ts else r, day))
        now = not r["removed_ts"] and _in_dates(r, day)
        if then != now:
            differ.append(r)
    if not differ:
        return False
    rows = database.get_activity(day)
    return any(matches_conditions(r, row) for r in differ for row in rows)
