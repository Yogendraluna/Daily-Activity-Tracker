"""Group a day into the short list of blocks shown on the Review screen, and
suggest what a rule made from one of them could say."""
from datetime import date, timedelta

import database
import effective
import rules
from classifier import APP_MAP, AUTHORING_CATEGORIES, BROWSER_EXES, _strip_browser_suffix
from config import IDLE_BREAK_CAP

JOIN_GAP = 900          # an entry joins its block after a gap of at most this
MIN_BLOCK = 120         # shorter blocks are gathered as quick switches
ATTENTION = 600         # work this long without a project gets a hint
MAX_NAMES = 200

_BROWSERS = {APP_MAP[e][0] for e in BROWSER_EXES if e in APP_MAP}


def _seconds(row):
    """Time as the day's totals count it: breaks are capped there too."""
    return min(row["duration"], IDLE_BREAK_CAP) if row["is_idle"] else row["duration"]


def _project(row):
    return row["project"] if effective.has_real_project(row) else None


def _key(row):
    project = _project(row)
    if row["is_idle"]:
        return ("away", project, row["category"])
    if project:
        return ("project", project, row["category"], row["is_work"])
    return ("app", row["app"], row["category"], row["is_work"])


def _origin(rows):
    """The strongest source among the values of these rows."""
    seen = {o for r in rows for o in r["origin"].values()}
    return next((o for o in ("correction", "rule") if o in seen), "detected")


def item(row):
    """One entry as the screen shows it."""
    return {"id": row["id"], "app": row["app"], "title": row["title"] or "",
            "project": _project(row), "category": row["category"],
            "is_work": row["is_work"], "is_idle": bool(row["is_idle"]),
            "work_follows": row["work_follows"],
            "start_ts": row["start_ts"], "end_ts": row["end_ts"],
            "seconds": _seconds(row), "origin": _origin([row]),
            "rule_id": row["rule_id"], "suggest": suggest(row)}


def _block(rows):
    by_app = {}
    for r in rows:
        by_app[r["app"]] = by_app.get(r["app"], 0) + _seconds(r)
    apps = sorted(by_app, key=by_app.get, reverse=True)
    first, seconds = rows[0], sum(map(_seconds, rows))
    project, idle = _project(first), bool(first["is_idle"])
    return {
        "ids": [r["id"] for r in rows], "app": apps[0], "apps": apps,
        "project": project, "category": first["category"],
        "is_work": first["is_work"], "is_idle": idle,
        # Whether "counts as work" comes from the category, not from a choice.
        "work_follows": all(r["work_follows"] for r in rows),
        "start_ts": first["start_ts"], "end_ts": max(r["end_ts"] for r in rows),
        "seconds": seconds, "entries": len(rows), "origin": _origin(rows),
        "rule_id": next((r["rule_id"] for r in rows if r["rule_id"]), None),
        # Someone who chose "no project" has already looked at it.
        "attention": (seconds >= ATTENTION and first["is_work"] and not idle and not project
                      and first["detected"]["category"] != "Idle"
                      and any(r["origin"]["project"] == "detected" for r in rows)),
        "suggest": suggest(max(rows, key=_seconds)),
        "items": [item(r) for r in rows],
    }


def blocks(rows):
    """`rows` are effective rows. Every entry ends up in exactly one block or
    in the quick switches, so their times always add up to the day."""
    groups, latest = [], {}
    for r in sorted(rows, key=lambda r: r["start_ts"]):
        key = _key(r)
        g = latest.get(key)
        if g is None or r["start_ts"] - g["end"] > JOIN_GAP:
            g = latest[key] = {"rows": [], "end": r["end_ts"]}
            groups.append(g)
        g["rows"].append(r)
        g["end"] = max(g["end"], r["end_ts"])
    out, quick = [], []
    for g in groups:
        if sum(map(_seconds, g["rows"])) < MIN_BLOCK:
            quick += g["rows"]
        else:
            out.append(_block(g["rows"]))
    quick.sort(key=lambda r: r["start_ts"])
    return {"blocks": out, "attention": sum(b["attention"] for b in out),
            "quick": {"seconds": sum(map(_seconds, quick)), "entries": len(quick),
                      "items": [item(r) for r in quick]}}


def suggest(row):
    """Conditions a rule made from this entry could start with; {} for away
    time, which rules never touch."""
    if row["detected"]["category"] == "Idle" or row["is_idle"]:
        return {}
    if row["detected"]["source"] in ("path", "carry") and row["detected"]["project"]:
        return {"detected_project": row["detected"]["project"]}
    if row["app"] in _BROWSERS:
        site = effective.site_of(row.get("url"))
        if site:
            return {"site": site}
        title = _strip_browser_suffix(row["title"] or "").strip()
        if title:
            return {"app": row["app"], "title_contains": title}
    return {"app": row["app"]}


def count_matches(conditions, today, days=30):
    """How many recorded entries of the last `days` days the conditions meet."""
    cond = rules.clean_conditions(conditions)
    first = (date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()
    return sum(effective.matches_conditions(cond, r)
               for r in database.get_activity_between(first, today))


def _recent_names(pairs):
    """Distinct names, most recent first; case differences are one name,
    spelled as it was used last."""
    seen = {}
    for name, ts in sorted(((n, t) for n, t in pairs if n), key=lambda p: -p[1]):
        seen.setdefault(name.casefold(), name)
    return list(seen.values())[:MAX_NAMES]


def _chosen(key):
    """Names the user has typed into corrections and rules."""
    return [(c.get(key), ts) for c, ts in rules.all_changes()]


def project_names():
    marks = ",".join("?" * len(AUTHORING_CATEGORIES))
    with database.get_conn() as conn:
        found = [tuple(r) for r in conn.execute(
            "SELECT project, MAX(end_ts) FROM activity WHERE is_idle=0 AND "
            f"(source IN ('path','carry','research') OR category IN ({marks})) "
            "GROUP BY project", sorted(AUTHORING_CATEGORIES))]
    return _recent_names(found + _chosen("project"))


def category_names():
    with database.get_conn() as conn:
        found = [tuple(r) for r in conn.execute(
            "SELECT category, MAX(end_ts) FROM activity WHERE is_idle=0 GROUP BY category")]
    return _recent_names(found + _chosen("category"))
