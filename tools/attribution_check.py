"""Read-only check of how well the tracker attributes file writes and browser
time. Run from the repo root:

    python tools/attribution_check.py [--since YYYY-MM-DD]

It reports (1) file-write credits still landing on apps that do not create
files, (2) cache / log paths still recorded as work, (3) how browser time
splits across categories, (4) how each file-creating app's time was
attributed (path / carry / title / none) and which paths Coding sessions
recorded, and (5) how Research time splits between research linked to a
project and unlinked learning. It never writes to the database.
"""
import argparse
import os
import sqlite3
import sys
from datetime import date, timedelta

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import classifier  # noqa: E402
import config  # noqa: E402
from watcher import IGNORED_SEGMENTS, _is_log_name  # noqa: E402

SOURCES = ("path", "carry", "title", "none")


def _browser_apps():
    return sorted({app for exe, (app, _cat) in classifier.APP_MAP.items()
                   if exe in classifier.BROWSER_EXES})


def _is_noise_path(path):
    norm = str(path).replace("/", "\\")
    head, name = norm.rsplit("\\", 1) if "\\" in norm else ("", norm)
    if any(seg.lower() in IGNORED_SEGMENTS for seg in head.split("\\")):
        return True
    return _is_log_name(name)


def _placeholders(items):
    return ",".join("?" * len(items))


def check(db_path, since):
    """Return the report sections for rows on or after `since`.

    All durations are in seconds."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        authoring = sorted(classifier.AUTHORING_CATEGORIES)
        credits = conn.execute(
            f"""SELECT app, category, project, SUM(duration) AS secs
                FROM activity
                WHERE day >= ? AND source IN ('path', 'carry')
                  AND (category IS NULL
                       OR category NOT IN ({_placeholders(authoring)}))
                GROUP BY app, category, project
                ORDER BY secs DESC, app, category, project""",
            [since, *authoring]).fetchall()

        paths = [r[0] for r in conn.execute(
            "SELECT DISTINCT path FROM activity "
            "WHERE day >= ? AND path IS NOT NULL AND path != '' "
            "ORDER BY path", (since,))]

        browsers = _browser_apps()
        split = conn.execute(
            f"""SELECT category, SUM(duration) AS secs FROM activity
                WHERE day >= ? AND app IN ({_placeholders(browsers)})
                GROUP BY category ORDER BY secs DESC""",
            [since, *browsers]).fetchall()

        by_source = conn.execute(
            f"""SELECT app, COALESCE(NULLIF(source, ''), 'none'), SUM(duration)
                FROM activity
                WHERE day >= ? AND is_idle = 0
                  AND category IN ({_placeholders(authoring)})
                GROUP BY 1, 2""",
            [since, *authoring]).fetchall()

        coding_paths = [r[0] for r in conn.execute(
            "SELECT DISTINCT path FROM activity "
            "WHERE day >= ? AND category = 'Coding' "
            "AND path IS NOT NULL AND path != '' ORDER BY path", (since,))]

        research = conn.execute(
            """SELECT COALESCE(NULLIF(source, ''), 'none'), SUM(duration)
               FROM activity WHERE day >= ? AND category = 'Research'
               GROUP BY 1 ORDER BY 2 DESC, 1""", (since,)).fetchall()
    finally:
        conn.close()

    return {
        "non_authoring_credits": [tuple(r) for r in credits],
        "noise_paths": [p for p in paths if _is_noise_path(p)],
        "browser_split": {(c or "(none)"): s for c, s in split},
        "authoring": {
            "by_app": _by_app(by_source),
            "coding_paths": coding_paths,
        },
        "research_split": {src: secs for src, secs in research},
    }


def _by_app(rows):
    """{app: {source: seconds}}, every source in SOURCES present, the app
    with the most time first."""
    apps = {}
    for app, source, secs in rows:
        apps.setdefault(app, dict.fromkeys(SOURCES, 0))
        apps[app][source] = apps[app].get(source, 0) + secs
    return dict(sorted(apps.items(),
                       key=lambda kv: (-sum(kv[1].values()), kv[0])))


def _minutes(seconds):
    return f"{seconds / 60:.1f} min"


def format_report(result, since):
    out = [f"Attribution check since {since}", ""]
    out.append("1. File-write credits on non-file-creating apps")
    credits = result["non_authoring_credits"]
    if credits:
        for app, cat, project, secs in credits:
            out.append(f"   {app} [{cat}] -> {project or '(no project)'}: "
                       f"{_minutes(secs)}")
    else:
        out.append("   none")
    out.append("")
    out.append("2. Cache / log paths recorded as work")
    if result["noise_paths"]:
        out.extend(f"   {p}" for p in result["noise_paths"])
    else:
        out.append("   none")
    out.append("")
    out.append("3. Browser time by category")
    split = result["browser_split"]
    if split:
        total = sum(split.values()) or 1
        for cat, secs in split.items():
            out.append(f"   {cat}: {_minutes(secs)} ({secs * 100 / total:.0f}%)")
    else:
        out.append("   no browser time")
    out.append("")
    out.append("4. File-creating apps by attribution source")
    by_app = result["authoring"]["by_app"]
    if by_app:
        for app, sources in by_app.items():
            parts = ", ".join(f"{src} {_minutes(secs)}"
                              for src, secs in sources.items())
            out.append(f"   {app}: {parts}")
    else:
        out.append("   no file-creating app time")
    out.append("   Paths recorded in Coding sessions:")
    if result["authoring"]["coding_paths"]:
        out.extend(f"     {p}" for p in result["authoring"]["coding_paths"])
    else:
        out.append("     none")
    out.append("")
    out.append("5. Research time: linked to a project vs learning")
    if result["research_split"]:
        for src, secs in result["research_split"].items():
            out.append(f"   {src}: {_minutes(secs)}")
    else:
        out.append("   no research time")
    return "\n".join(out)


def main(argv=None):
    default_since = (date.today() - timedelta(days=7)).isoformat()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--since", default=default_since,
                    help="first day to include, YYYY-MM-DD (default: 7 days ago)")
    ap.add_argument("--db", default=str(config.DB_PATH),
                    help="database path (default: data/activity.db)")
    args = ap.parse_args(argv)
    print(format_report(check(args.db, args.since), args.since))
    return 0


if __name__ == "__main__":
    sys.exit(main())
