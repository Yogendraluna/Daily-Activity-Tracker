"""Build the end-of-day report. Uses the local AI model when AI is switched on
and reachable, otherwise a clean rule-based markdown summary."""
import re
import time
from collections import defaultdict
from datetime import datetime

from config import IDLE_BREAK_CAP, REPORTS_DIR
from database import get_report, get_todos, save_report
from classifier import NON_WORK_CATEGORIES, is_work_category  # noqa: F401 (re-exported)
from effective import day_rows, has_real_project, live_row
import llm
import settings
import tracker


_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_day(day):
    """A day string is only ever YYYY-MM-DD. Guards file paths against traversal."""
    return bool(day) and bool(_DAY_RE.match(day))


def _write_md(day, markdown):
    """Write the .md export only for a well-formed day (never a crafted path)."""
    if not is_day(day):
        return
    try:
        (REPORTS_DIR / f"{day}.md").write_text(markdown, encoding="utf-8")
    except Exception as e:
        print(f"[summarizer] could not write md file: {e}")


def _fmt_dur(seconds):
    m = int(round(seconds / 60))
    if m < 60:
        return f"{m}m"
    return f"{m // 60}h {m % 60}m"


def _subject(row):
    """What a row is *about*. Research rows linked to a project are about that
    project; unlinked research is learning, grouped by topic. Everything else
    is about its project, or "General". Works on flushed rows and on the live
    session (which has no `source`: linking happens at flush). A project set by
    a correction or a rule always counts."""
    if (row.get("category") or "Other") == "Research":
        if has_real_project(row):
            return row["project"]
        return f"Learning: {row.get('topic') or 'General'}"
    return row.get("project") or "General"


def _aggregate(day):
    """Return structured breakdown for the day (idle excluded). Includes the
    tracker's in-progress session so 'active time' reflects the app in use now.

    Groups are keyed (app, subject, category, is_work) so that, for example, a
    Leisure YouTube row and a plain Browser YouTube row stay apart. Rows come
    with the user's corrections and rules applied."""
    all_rows = day_rows(day)
    rows = [r for r in all_rows if not r["is_idle"]]
    total = sum(r["duration"] for r in rows)

    by_app = defaultdict(float)
    by_cat = defaultdict(float)
    by_proj = defaultdict(float)          # (app, subject, category, is_work) -> seconds
    group_titles = defaultdict(set)
    group_urls = defaultdict(set)

    def add(row, dur):
        cat = row.get("category") or "Other"
        key = (row["app"], _subject(row), cat, row["is_work"])
        by_app[row["app"]] += dur
        by_cat[cat] += dur
        by_proj[key] += dur
        if row.get("title"):
            group_titles[key].add(row["title"])
        if row.get("url"):
            group_urls[key].add(row["url"])

    for r in rows:
        add(r, r["duration"])

    # Cap each idle block so old/oversized "away" rows can't inflate breaks.
    idle = sum(min(r["duration"], IDLE_BREAK_CAP) for r in all_rows if r["is_idle"])

    # Fold in the live, not-yet-flushed session (today only).
    live = tracker.live_session()
    if live and live["elapsed"] >= 1 and day == datetime.now().strftime("%Y-%m-%d"):
        live = live_row(live, day)
        dur = live["elapsed"]
        if live["is_idle"]:
            idle += dur
        else:
            total += dur
            add(live, dur)

    keys = set(group_titles) | set(group_urls)
    return {
        "total": total,
        "idle": idle,
        "by_app": dict(by_app),
        "by_cat": dict(by_cat),
        "by_proj": dict(by_proj),
        "proj_titles": {k: sorted(group_titles[k] | group_urls[k])[:8]
                        for k in keys},
        # Distinct titles (pages/videos/files); URLs only when nothing is titled.
        "proj_count": {k: len(group_titles[k]) or len(group_urls[k])
                       for k in keys},
    }


# Apps that usually mean a meeting / call happened.
MEETING_APPS = {"Zoom", "Microsoft Teams", "Discord", "Slack", "WhatsApp",
                "Google Meet", "Skype"}

def _build_context(day):
    """A rich text digest fed to the model so it can name concrete tasks."""
    agg = _aggregate(day)
    lines = [f"Date: {day}", f"Total active time: {_fmt_dur(agg['total'])}", ""]

    lines.append("WORK ITEMS (each = an app + the subject inferred from its "
                 "file/window/tab titles). The user names files after the "
                 "project, so the subject is the real project/task name:")
    for key, sec in sorted(agg["by_proj"].items(), key=lambda x: -x[1]):
        app, proj, cat, is_work = key
        if sec < 60 or not is_work:
            continue
        titles = agg["proj_titles"].get(key, [])
        n = agg["proj_count"].get(key, len(titles))
        meeting = " [MEETING/CALL app]" if app in MEETING_APPS else ""
        if cat == "Research" and not proj.startswith("Learning: "):
            lines.append(f"- App: {app} | RESEARCH for this project: {proj} | "
                         f"Time: {_fmt_dur(sec)} | Distinct videos/pages: {n}")
            shown = titles[:6]
        elif cat == "Research":
            lines.append(f"- App: {app} | Subject: {proj} | "
                         f"Time: {_fmt_dur(sec)} | Distinct videos/pages: {n}")
            shown = [t for t in titles if not t.startswith(("http://", "https://"))]
            shown = (shown or titles)[:3]
        elif cat == "YouTube Channel":
            lines.append(f"- App: {app} | YouTube channel work | Subject: {proj} | "
                         f"Time: {_fmt_dur(sec)} | Distinct videos/pages: {n}")
            shown = titles[:6]
        else:
            lines.append(f"- App: {app}{meeting} | Subject: {proj} | "
                         f"Time: {_fmt_dur(sec)} | Distinct files/tabs: {n}")
            shown = titles[:6]
        if shown:
            lines.append("    titles: " + " | ".join(shown))

    lines.append("\nTime by category: " + ", ".join(
        f"{c} {_fmt_dur(s)}" for c, s in
        sorted(agg["by_cat"].items(), key=lambda x: -x[1])))

    todos = get_todos(day)
    if todos:
        lines.append("\nUSER'S OWN TODO LIST (their exact wording and level of "
                     "detail — mirror this style; mark which they worked on):")
        for t in todos:
            lines.append(f"- {'[DONE]' if t['done'] else '[open]'} {t['text']}")
    return "\n".join(lines), agg, todos


def _work_item_line(app, proj, sec, n):
    """Turn one tracked (app, subject) into a concise work-done line."""
    subject = proj if proj and proj != "General" else app
    if app in MEETING_APPS:
        return f"Meeting / call on {app}"
    extras = []
    # Mention the tool when it isn't already the subject.
    if app.lower() not in subject.lower():
        extras.append(app)
    if n > 1:
        extras.append(f"{n} files/tabs")
    tail = f" ({', '.join(extras)})" if extras else ""
    return f"{subject}{tail}"


def _rule_based_tasks(day, agg, todos):
    """Build the work-done task list + notes from tracked activity (no model)."""
    items = []
    for key, sec in sorted(agg["by_proj"].items(), key=lambda x: -x[1]):
        app, proj, cat, is_work = key
        if sec < 120 or not is_work:         # skip blips & non-work
            continue
        n = agg["proj_count"].get(key, 0)
        if cat == "Research" and proj.startswith("Learning: "):
            items.append(f"{proj} · {_fmt_dur(sec)}")
        elif cat == "Research":
            items.append(f"{proj} — research ({n} videos/pages)")
        elif cat == "YouTube Channel":
            named = proj if proj not in ("General", "YouTube") else ""
            items.append(f"YouTube channel: {named}" if named else "YouTube channel")
        else:
            items.append(_work_item_line(app, proj, sec, n))
    for t in todos:                        # fold in completed todos not covered
        if t["done"] and not any(t["text"].lower() in it.lower() for it in items):
            items.append(t["text"])
    tasks = [{"text": it, "status": "done"} for it in items]

    top = sorted(agg["by_cat"].items(), key=lambda x: -x[1])
    notes = ""
    if top:
        cats = ", ".join(c for c, _ in top[:3])
        notes = f"Focused mainly on {cats}. Total active time {_fmt_dur(agg['total'])}."
    return tasks, notes


SYSTEM_PROMPT = (
    "You turn raw computer-activity data into a crisp end-of-day WORK DONE log "
    "— the kind a person pastes into a task tracker or sends their manager. "
    "Each work item is one short line naming a concrete task or deliverable in "
    "professional project language. You are strictly grounded: you NEVER invent "
    "people's names, exact numbers, meetings, or facts that are not present in "
    "the data. If a detail isn't in the data, you leave it out."
)


def _parse_ai(md):
    """Split the model's markdown into (list-of-task-strings, notes-string)."""
    tasks, notes, section = [], [], None
    for raw in md.splitlines():
        line = raw.strip()
        low = line.lower()
        if low.startswith("## "):
            if "work done" in low:
                section = "work"
            elif "summary" in low or "note" in low:
                section = "notes"
            else:
                section = "other"
            continue
        if line.startswith("#") or line.startswith("---"):
            continue
        if section == "work":
            m = re.match(r"^\d+[.)]\s+(.*)$", line)
            if m:
                t = m.group(1).strip().strip("*").strip()
                if t:
                    tasks.append(t)
        elif section == "notes":
            if line and not line.startswith(("-", "_", "*")):
                notes.append(line)
    return tasks, " ".join(notes).strip()


def _ai_tasks(day, context):
    """Ask LM Studio for the work-done list + a short summary. Returns
    (tasks, notes, model) or None."""
    prompt = (
        "From my activity data below, produce TWO markdown sections and nothing "
        "else.\n\n"
        "## Work Done\n"
        "A NUMBERED list. Each item = ONE concise line naming a concrete "
        "task/deliverable, as it would appear on a task board. Style/length "
        "example (base yours entirely on MY data, not these):\n"
        "1. Museum Artefact Correction (4 artefacts)\n"
        "2. Meeting for feedback on the AI exhibit space\n"
        "3. R&D on 2D video to 3D video (3D immersion)\n"
        "4. Check resumes of 3D artist\n\n"
        "## Summary\n"
        "2-3 sentences describing the day overall.\n\n"
        "RULES:\n"
        "- Build each line from the file/tab/project names in the data. I name "
        "files after the project, so 'CityScene.blend' = work on CityScene.\n"
        "- Add a short parenthetical ONLY when the data supports it (tool, number "
        "of distinct files/tabs, research topic). NEVER invent counts, names or "
        "topics.\n"
        "- Merge scattered app-switching into one meaningful task; no raw app "
        "names or durations inside the lines.\n"
        "- Treat a meeting/call app as a meeting only if the data marks it "
        "[MEETING/CALL app].\n"
        "- Reuse my TODO wording for tasks I actually worked on.\n"
        "- Comprehensive but each line SHORT; most-significant first.\n\n"
        f"--- ACTIVITY DATA ---\n{context}\n--- END DATA ---"
    )
    result = llm.chat(prompt, system=SYSTEM_PROMPT)
    if not result:
        return None
    text, model = result
    task_texts, notes = _parse_ai(text)
    if not task_texts:
        return None
    return [{"text": t, "status": "done"} for t in task_texts], notes, model


def _build_markdown(day, tasks, notes, agg, todos, engine_label):
    """Readable markdown (for the exported .md file / plain-text view)."""
    md = [f"# Work Report — {day}", "", "## Work Done"]
    if tasks:
        for i, t in enumerate(tasks, 1):
            suffix = "" if t["status"] == "done" else f" — _{t['status'].replace('_', ' ')}_"
            md.append(f"{i}. {t['text']}{suffix}")
            for s in t.get("subtasks", []):
                md.append(f"   - [{'x' if s['done'] else ' '}] {s['text']}")
    else:
        md.append("_No tracked work yet._")

    md.append(f"\n## Time breakdown  ·  active {_fmt_dur(agg['total'])}, "
              f"breaks {_fmt_dur(agg['idle'])}")
    for cat, sec in sorted(agg["by_cat"].items(), key=lambda x: -x[1]):
        md.append(f"- **{cat}** — {_fmt_dur(sec)}")

    md.append("\n## Todos")
    if todos:
        for t in todos:
            md.append(f"- [{'x' if t['done'] else ' '}] {t['text']}")
    else:
        md.append("_No todos logged._")

    if notes:
        md.append("\n## AI Notes")
        md.append(notes)

    md.append(f"\n---\n_Generated {datetime.now():%Y-%m-%d %H:%M} · {engine_label}._")
    return "\n".join(md)


def _persist(day, tasks, notes, engine, agg, todos, as_of):
    markdown = _build_markdown(day, tasks, notes, agg, todos, engine)
    save_report(day, markdown, engine, as_of, ai_notes=notes, tasks=tasks)
    _write_md(day, markdown)
    return markdown


def generate_report(day=None, ai_only=False, prefer_ai=True, replace_ai=True):
    """Generate + persist the report for `day` (default today).

    If `ai_only` is True, do nothing unless the local model produces the report
    (used by the background upgrade pass so a rule-based report is never
    re-saved as rule-based). If `prefer_ai` is False, skip the model entirely
    and use the fast rule-based path (used by the Test seeder). If `replace_ai`
    is False, a report the model wrote is not replaced by a rule-based one."""
    if day is None:
        day = datetime.now().strftime("%Y-%m-%d")

    # The report is dated from when its data was read: the model can take
    # minutes, and a correction made meanwhile must show as newer.
    as_of = time.time()
    context, agg, todos = _build_context(day)

    ai = (_ai_tasks(day, context)
          if prefer_ai and settings.get("ai_enabled") else None)
    if ai:
        tasks, notes, model = ai
        engine = f"{llm.ENGINE_PREFIX}{model}"
    else:
        if ai_only:
            return {"day": day, "engine": None, "markdown": None, "skipped": True}
        old = None if replace_ai else get_report(day)
        if old and (old["engine"] or "").startswith(llm.ENGINE_PREFIX):
            return {"day": day, "engine": old["engine"], "markdown": old["markdown"],
                    "kept_ai": True}
        tasks, notes = _rule_based_tasks(day, agg, todos)
        engine = "rule-based"

    markdown = _persist(day, tasks, notes, engine, agg, todos, as_of)
    return {"day": day, "engine": engine, "markdown": markdown, "tasks": tasks,
            "ai_notes": notes}


def rebuild_report_markdown(day):
    """Refresh the stored markdown + .md file from the (possibly hand-edited)
    tasks, without changing engine/edited state. Call after task edits."""
    from database import get_report_tasks, get_subtasks_for_day
    rep = get_report(day)
    if not rep:
        return
    subs = get_subtasks_for_day(day)
    tasks = [{"text": t["text"], "status": t["status"],
              "subtasks": subs.get(t["id"], [])} for t in get_report_tasks(day)]
    _, agg, todos = _build_context(day)
    markdown = _build_markdown(day, tasks, rep.get("ai_notes") or "", agg, todos,
                               rep.get("engine") or "edited")
    with __import__("database").get_conn() as conn:
        conn.execute("UPDATE reports SET markdown=? WHERE day=?", (markdown, day))
    _write_md(day, markdown)
