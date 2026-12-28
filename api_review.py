"""JSON API behind the Review screen and the rules list. server.py's guard
already limits it to this PC and to the dashboard's own pages."""
import time
from datetime import date, datetime

from flask import Blueprint, jsonify, request

import effective
import review
import rules
import tracker
from classifier import NON_WORK_CATEGORIES
from rules import RuleError
from summarizer import is_day

bp = Blueprint("review_api", __name__, url_prefix="/api")


@bp.errorhandler(RuleError)
def _refused(e):
    return jsonify({"error": str(e)}), 400


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _day(day):
    try:
        if is_day(day):
            return date.fromisoformat(day).isoformat()
    except ValueError:
        pass
    raise RuleError("That is not a date.")


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        raise RuleError("Nothing was sent.")
    return data


def _id(value, optional=False):
    if (value is None and optional) or (isinstance(value, int) and not isinstance(value, bool)):
        return value
    raise RuleError("Something is missing. Reload the page.")


def _live(day):
    live = tracker.live_session()
    if not live or live["elapsed"] < 1 or day != _today():
        return None
    r = effective.live_row(live, day)
    return {"app": r["app"], "title": r["title"] or "", "category": r["category"],
            "project": r["project"] if effective.has_real_project(r) else None,
            "is_work": r["is_work"], "is_idle": bool(r["is_idle"]),
            "start_ts": r["start_ts"], "seconds": int(r["elapsed"])}


def _payload(day, **extra):
    return jsonify({
        "day": day, **review.blocks(effective.day_rows(day)),
        "reviewed": rules.reviewed_ts(day) is not None, "live": _live(day),
        "projects": review.project_names(), "categories": review.category_names(),
        "non_work": sorted(NON_WORK_CATEGORIES),
        **extra})


@bp.get("/review/<day>")
def read(day):
    return _payload(_day(day))


@bp.post("/review/<day>/correct")
def correct(day):
    day, data = _day(day), _body()
    rule, conditions, from_day = data.get("rule"), None, None
    if rule is not None:
        if not isinstance(rule, dict) or rule.get("scope") not in ("today", "all"):
            raise RuleError("Choose which days the rule is for.")
        conditions = rules.clean_conditions(rule.get("conditions"))
        # "From today" means today, also when an older day is being corrected.
        from_day = _today() if rule["scope"] == "today" else None
    cid, rid = rules.save_correction_with_rule(
        day, data.get("ids"), data.get("changes"), conditions, from_day, time.time(),
        _id(data.get("replaces"), True))
    return _payload(day, correction_id=cid, rule_id=rid)


@bp.post("/review/<day>/reset")
def reset(day):
    day = _day(day)
    rules.reset_entries(day, _body().get("ids"), time.time())
    return _payload(day)


@bp.post("/review/undo")
def undo():
    data = _body()
    day = _day(data.get("day"))
    rules.undo_both(_id(data.get("correction_id")), _id(data.get("rule_id"), True), time.time())
    return _payload(day)


@bp.post("/review/<day>/reviewed")
def reviewed(day):
    day, on = _day(day), _body().get("on")
    if not isinstance(on, bool):
        raise RuleError("Choose on or off.")
    rules.set_reviewed(day, on, time.time())
    return jsonify({"reviewed": on})


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
def _sentence(rule):
    cond = [rule["app"], rule["title_contains"] and f"title contains “{rule['title_contains']}”",
            rule["site"], rule["detected_project"]
            and f"project detected as “{rule['detected_project']}”"]
    c, then = rule["changes"], []
    if "project" in c:
        then.append(c["project"] or "no project")
    if "category" in c:
        then.append(c["category"])
    if "is_work" in c:
        then.append("counts as work" if c["is_work"] else "does not count as work")
    return ", ".join(filter(None, cond)) + " → " + ", ".join(then)


def _rules():
    return jsonify({"rules": [
        {"id": r["id"], "text": _sentence(r), "changes": r["changes"], "from_day": r["from_day"],
         "conditions": {k: r[k] for k in rules.CONDITIONS}}
        for r in reversed(rules.active_rules())]})


@bp.get("/rules")
def list_rules():
    return _rules()


@bp.post("/rules/preview")
def preview():
    return jsonify({"matches": review.count_matches(_body().get("conditions"), _today())})


@bp.post("/rules/<int:rid>")
def edit_rule(rid):
    data = _body()
    rules.replace_rule(rid, data.get("conditions"), data.get("changes"), time.time())
    return _rules()


@bp.post("/rules/<int:rid>/remove")
def remove(rid):
    mode = _body().get("mode")
    if mode == "stop":
        rules.stop_rule(rid, _today(), time.time())
    elif mode == "everywhere":
        rules.remove_rule(rid, time.time())
    else:
        raise RuleError("Choose how to remove the rule.")
    return _rules()
