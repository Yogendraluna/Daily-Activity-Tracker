"""Build the end-of-day report. Uses Claude when ANTHROPIC_API_KEY is set,
otherwise falls back to a clean rule-based markdown summary."""
import re
import time
from collections import defaultdict
from datetime import datetime

from config import IDLE_BREAK_CAP, REPORTS_DIR
from database import get_activity, get_todos, save_report
import llm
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


def _aggregate(day):
    """Return structured breakdown for the day (idle excluded). Includes the
    tracker's in-progress session so 'active time' reflects the app in use now."""
    all_rows = get_activity(day)
    rows = [r for r in all_rows if not r["is_idle"]]
    total = sum(r["duration"] for r in rows)

    by_app = defaultdict(float)
    by_cat = defaultdict(float)
    by_proj = defaultdict(float)          # (app, project) -> seconds
    proj_cat = {}                          # (app, project) -> category
    proj_titles = defaultdict(set)
    for r in rows:
        cat = r["category"] or "Other"
        by_app[r["app"]] += r["duration"]
        by_cat[cat] += r["duration"]
        proj = r["project"] or "General"
        by_proj[(r["app"], proj)] += r["duration"]
        proj_cat[(r["app"], proj)] = cat
        if r["title"]:
            proj_titles[(r["app"], proj)].add(r["title"])
        if r.get("url"):
            proj_titles[(r["app"], proj)].add(r["url"])

    # Cap each idle block so old/oversized "away" rows can't inflate breaks.
    idle = sum(min(r["duration"], IDLE_BREAK_CAP) for r in all_rows if r["is_idle"])

    # Fold in the live, not-yet-flushed session (today only).
    live = tracker.live_session()
    if live and live["elapsed"] >= 1 and day == datetime.now().strftime("%Y-%m-%d"):
        dur = live["elapsed"]
        if live["is_idle"]:
            idle += dur
        else:
            total += dur
            by_app[live["app"]] += dur
            by_cat[live["category"] or "Other"] += dur
            proj = live["project"] or "General"
            by_proj[(live["app"], proj)] += dur
            proj_cat[(live["app"], proj)] = live["category"] or "Other"
            if live["title"]:
                proj_titles[(live["app"], proj)].add(live["title"])
            if live.get("url"):
                proj_titles[(live["app"], proj)].add(live["url"])

    return {
        "total": total,
        "idle": idle,
        "by_app": dict(by_app),
        "by_cat": dict(by_cat),
        "by_proj": dict(by_proj),
        "proj_cat": proj_cat,
        "proj_titles": {k: sorted(v)[:8] for k, v in proj_titles.items()},
        "proj_count": {k: len(v) for k, v in proj_titles.items()},
    }


# Apps that usually mean a meeting / call happened.
MEETING_APPS = {"Zoom", "Microsoft Teams", "Discord", "Slack", "WhatsApp",
                "Google Meet", "Skype"}

# Categories that are never "work done" (background / entertainment / OS noise).
# Leisure still appears in the Today breakdown — the hours are real and hiding
# them would be dishonest — but it is kept out of the AI context, the work-done
# list and anything exported downstream.
NON_WORK_CATEGORIES = {"Music", "System", "Leisure"}


def _is_work(agg, app, proj):
    return agg["proj_cat"].get((app, proj), "") not in NON_WORK_CATEGORIES


def _build_context(day):
    """A rich text digest fed to the model so it can name concrete tasks."""
    agg = _aggregate(day)
    lines = [f"Date: {day}", f"Total active time: {_fmt_dur(agg['total'])}", ""]

    lines.append("WORK ITEMS (each = an app + the subject inferred from its "
                 "file/window/tab titles). The user names files after the "
                 "project, so the subject is the real project/task name:")
    for (app, proj), sec in sorted(agg["by_proj"].items(), key=lambda x: -x[1]):
        if sec < 60 or not _is_work(agg, app, proj):
            continue
        titles = agg["proj_titles"].get((app, proj), [])
        n = agg["proj_count"].get((app, proj), len(titles))
        meeting = " [MEETING/CALL app]" if app in MEETING_APPS else ""
        lines.append(f"- App: {app}{meeting} | Subject: {proj} | "
                     f"Time: {_fmt_dur(sec)} | Distinct files/tabs: {n}")
        if titles:
            lines.append("    titles: " + " | ".join(titles[:6]))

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
    for (app, proj), sec in sorted(agg["by_proj"].items(), key=lambda x: -x[1]):
        if sec < 120 or not _is_work(agg, app, proj):   # skip blips & non-work
            continue
        n = agg["proj_count"].get((app, proj), 0)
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


def _persist(day, tasks, notes, engine, agg, todos):
    markdown = _build_markdown(day, tasks, notes, agg, todos, engine)
    save_report(day, markdown, engine, time.time(), ai_notes=notes, tasks=tasks)
    _write_md(day, markdown)
    return markdown


def generate_report(day=None, ai_only=False, prefer_ai=True):
    """Generate + persist the report for `day` (default today).

    If `ai_only` is True, do nothing unless the local model produces the report
    (used by the background upgrade pass so a rule-based report is never
    re-saved as rule-based). If `prefer_ai` is False, skip the model entirely
    and use the fast rule-based path (used by the Test seeder)."""
    if day is None:
        day = datetime.now().strftime("%Y-%m-%d")

    context, agg, todos = _build_context(day)

    ai = _ai_tasks(day, context) if prefer_ai else None
    if ai:
        tasks, notes, model = ai
        engine = f"{llm.ENGINE_PREFIX}{model}"
    else:
        if ai_only:
            return {"day": day, "engine": None, "markdown": None, "skipped": True}
        tasks, notes = _rule_based_tasks(day, agg, todos)
        engine = "rule-based"

    markdown = _persist(day, tasks, notes, engine, agg, todos)
    return {"day": day, "engine": engine, "markdown": markdown, "tasks": tasks,
            "ai_notes": notes}


def rebuild_report_markdown(day):
    """Refresh the stored markdown + .md file from the (possibly hand-edited)
    tasks, without changing engine/edited state. Call after task edits."""
    from database import get_report, get_report_tasks, get_subtasks_for_day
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
