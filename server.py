"""Flask dashboard + JSON API for todos, activity and reports."""
import os
import time
from datetime import datetime

from flask import Flask, jsonify, make_response, request, render_template

import api_review
import api_settings
import autostart
import database as db
import effective
import llm
import settings
import tracker
from config import REPORTS_DIR
from scheduler import upgrade_pending_reports
from summarizer import _aggregate, _fmt_dur, generate_report, rebuild_report_markdown

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True  # pick up index.html edits w/o restart
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024  # reject oversized request bodies
app.register_blueprint(api_review.bp)
app.register_blueprint(api_settings.bp)
app.register_blueprint(api_settings.setup_bp)

VALID_STATUS = {"done", "in_progress", "pending"}
MAX_TEXT = 500

# Set by app.py so the dashboard can pause/resume + read state.
TRACKER = None


def _dev():
    """The Test tools can add sample data and delete a day, so they exist only
    when asked for."""
    return os.environ.get("AI_TODO_DEV", "").strip() == "1"


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _body():
    """Request JSON as a dict, never raising on a bad/empty body."""
    return request.get_json(silent=True) or {}


def _clean_text(v):
    return (v or "").strip()[:MAX_TEXT]


def _safe_day(day):
    """Return day only if it's a real YYYY-MM-DD, else today — blocks path
    traversal / junk from reaching file paths and queries."""
    from summarizer import is_day
    return day if is_day(day) else _today()


_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


@app.before_request
def _guard_host():
    """Only serve requests addressed to the local machine. Blocks DNS-rebinding
    where a remote page tries to reach this API via a hostname that resolves to
    127.0.0.1 (the Host header would be the attacker's domain, not localhost)."""
    host = (request.host or "").split(":")[0].lower()
    if host not in _LOCAL_HOSTS:
        # A non-local Host means another device on the network. The dashboard
        # is never served there — it has no login and carries months of
        # activity, calendar data and destructive test endpoints. Only the
        # capture surface answers, and only if every condition holds.
        import lan
        # Each condition is evaluated separately so the reason can be recorded:
        # a single combined check makes a refusal impossible to diagnose from
        # the phone, which only ever sees "forbidden host".
        # Typing the bare address on a phone lands on "/", which is not a
        # capture path. Sending an opaque 403 for that is hostile: bounce to
        # the capture page instead and let the token check speak for itself.
        if lan.enabled() and request.method == "GET" and request.path in ("/", ""):
            from flask import redirect
            k = request.args.get("k")
            return redirect("/m?k=" + k if k else "/m", code=302)

        why = None
        if not lan.enabled():
            why = "lan capture is off"
        elif not lan.is_capture_path(request.path):
            why = "not a capture path (only /m and /api/notes are exposed)"
        elif not lan.is_private_addr(request.remote_addr):
            why = f"source {request.remote_addr!r} is not a private LAN address"
        elif not lan.check_token(request):
            has = {"header": bool(request.headers.get("X-Note-Token")),
                   "query": bool(request.args.get("k")),
                   "cookie": bool(request.cookies.get(lan.COOKIE))}
            why = f"token missing or wrong (supplied: {has})"
        if why:
            lan.log_denied(why, request)
            return jsonify({"error": "forbidden host", "why": why}), 403
        # Capture requests stop here on purpose: the phone's Origin is its own
        # LAN address, so the localhost CSRF rule below would reject every one.
        # The token is what protects this surface — a hostile page in the
        # phone's browser cannot read it cross-origin.
        return None

    # CSRF guard: the Host check above can't stop a page on evil.com from POSTing
    # straight to 127.0.0.1 (the Host header is still 127.0.0.1). So for any
    # state-changing request, reject a cross-site Origin/Referer. Same-origin
    # dashboard calls send Origin http://127.0.0.1:<port>; non-browser clients
    # (and the OAuth flow) send neither header and are allowed through.
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source:
            from urllib.parse import urlparse
            src_host = (urlparse(source).hostname or "").lower()
            if src_host and src_host not in _LOCAL_HOSTS:
                return jsonify({"error": "forbidden origin"}), 403


@app.before_request
def _guard_test_tools():
    if request.path.startswith("/api/test/") and not _dev():
        return jsonify({"error": "Not Found", "status": 404}), 404


@app.errorhandler(Exception)
def _json_errors(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify({"error": e.name, "status": e.code}), e.code
    app.logger.exception("Unhandled error")
    return jsonify({"error": "internal error"}), 500


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------
@app.route("/api/status")
def status():
    wanted = settings.get("ai_enabled")
    online = wanted and llm.is_online()
    return jsonify({
        "today": _today(),
        "paused": bool(TRACKER.paused) if TRACKER else False,
        "autostart": autostart.is_enabled(),
        "setup_done": settings.get("setup_done"),
        "dev": _dev(),
        "ai_wanted": wanted,
        "ai_enabled": online,
        "ai_model": llm.detect_model() if online else None,
        "now": datetime.now().strftime("%H:%M"),
    })


@app.route("/api/pause", methods=["POST"])
def pause():
    paused = TRACKER.toggle_pause() if TRACKER else False
    return jsonify({"paused": paused})


@app.route("/api/autostart/toggle", methods=["POST"])
def autostart_toggle():
    return jsonify({"autostart": autostart.toggle()})


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------
@app.route("/api/today")
def today_activity():
    day = request.args.get("day", _today())
    agg = _aggregate(day)
    rows = effective.day_rows(day)
    timeline = [{
        "app": r["app"], "title": r["title"], "project": r["project"],
        "category": r["category"], "duration": r["duration"],
        "dur_h": _fmt_dur(r["duration"]),
        "start": datetime.fromtimestamp(r["start_ts"]).strftime("%H:%M"),
        "end": datetime.fromtimestamp(r["end_ts"]).strftime("%H:%M"),
        "idle": bool(r["is_idle"]),
    } for r in rows]

    # Append the live, in-progress session (today only) as an open entry.
    live = tracker.live_session()
    if live and live["elapsed"] >= 1 and day == _today():
        live = effective.live_row(live, day)
        timeline.append({
            "app": live["app"], "title": live["title"], "project": live["project"],
            "category": live["category"], "duration": int(live["elapsed"]),
            "dur_h": _fmt_dur(live["elapsed"]),
            "start": datetime.fromtimestamp(live["start_ts"]).strftime("%H:%M"),
            "end": "now", "idle": bool(live["is_idle"]),
        })

    def pack(d):
        return sorted(
            [{"label": k, "seconds": v, "human": _fmt_dur(v)} for k, v in d.items()],
            key=lambda x: -x["seconds"],
        )

    # Projects & files: drop non-work (Spotify/System) and merge duplicates
    # (e.g. YouTube listed many times) by a normalized app+project key.
    merged = {}
    for (a, p, _cat, is_work), s in agg["by_proj"].items():
        if not is_work:
            continue
        key = (a, (p or "").strip().lower())
        if key in merged:
            merged[key]["seconds"] += s
        else:
            merged[key] = {"app": a, "project": p, "seconds": s}
    projects = sorted(
        [{**v, "human": _fmt_dur(v["seconds"])} for v in merged.values()],
        key=lambda x: -x["seconds"],
    )
    return jsonify({
        "day": day,
        "total": agg["total"], "total_h": _fmt_dur(agg["total"]),
        "idle": agg["idle"], "idle_h": _fmt_dur(agg["idle"]),
        "by_category": pack(agg["by_cat"]),
        "by_app": pack(agg["by_app"]),
        "projects": projects,
        "timeline": list(reversed(timeline)),
    })


# ---------------------------------------------------------------------------
# Todos
# ---------------------------------------------------------------------------
@app.route("/api/todos")
def todos():
    day = request.args.get("day", _today())
    return jsonify(db.get_todos(day))


@app.route("/api/todos/all")
def todos_all():
    return jsonify(db.get_all_todos())


@app.route("/api/todos", methods=["POST"])
def add_todo():
    data = _body()
    text = _clean_text(data.get("text"))
    day = data.get("day") or _today()
    if text:
        tid = db.add_todo(text, day)
        for s in (data.get("subtasks") or [])[:50]:
            st = _clean_text(s.get("text") if isinstance(s, dict) else s)
            if st:
                db.add_todo_subtask(tid, st, bool(s.get("done")) if isinstance(s, dict) else False)
    return jsonify(db.get_todos(day))


def _sync_todo_workdone(day, todo_id):
    """When a todo becomes done (incl. via its sub-tasks), mirror it into Work
    Done; when it re-opens, remove it — same rule as checking a todo directly."""
    info = db.todo_is_done(todo_id)
    if not info:
        return
    text = info["text"]
    if info["done"]:
        if not db.report_task_exists(day, text):
            db.add_report_task(day, text, "done")
    else:
        db.delete_report_tasks_by_text(day, text)
    rebuild_report_markdown(day)


@app.route("/api/todo/<int:todo_id>/subtask", methods=["POST"])
def todo_subtask_add(todo_id):
    data = _body()
    text = _clean_text(data.get("text"))
    if text:
        db.add_todo_subtask(todo_id, text, bool(data.get("done")))
    day = data.get("day") or _today()
    _sync_todo_workdone(day, todo_id)
    return jsonify(_report_payload(day))


@app.route("/api/todo-subtask/<int:sid>/toggle", methods=["POST"])
def todo_subtask_toggle(sid):
    data = _body()
    db.toggle_todo_subtask(sid, bool(data.get("done")))
    day = data.get("day") or _today()
    if data.get("todo_id"):
        _sync_todo_workdone(day, int(data["todo_id"]))
    return jsonify(_report_payload(day))


@app.route("/api/todo-subtask/<int:sid>", methods=["DELETE"])
def todo_subtask_delete(sid):
    db.delete_todo_subtask(sid)
    return jsonify(_report_payload(request.args.get("day") or _today()))


@app.route("/api/todos/<int:todo_id>/toggle", methods=["POST"])
def toggle_todo(todo_id):
    db.toggle_todo(todo_id, bool(_body().get("done")), time.time())
    return jsonify({"ok": True})


@app.route("/api/todos/<int:todo_id>", methods=["PUT"])
def edit_todo(todo_id):
    text = _clean_text(_body().get("text"))
    if text:
        db.edit_todo(todo_id, text)
    return jsonify({"ok": True})


@app.route("/api/todos/<int:todo_id>", methods=["DELETE"])
def delete_todo(todo_id):
    db.delete_todo(todo_id)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
@app.route("/api/days")
def days():
    return jsonify(db.get_days_with_data())


def _report_payload(day):
    """Everything the Reports screen needs for one day."""
    rep = db.get_report(day)
    agg = _aggregate(day)
    tasks = db.get_report_tasks(day)
    subs_by_task = db.get_subtasks_for_day(day)
    for t in tasks:
        subs = subs_by_task.get(t["id"], [])
        t["subtasks"] = subs
        t["sub_done"] = sum(1 for s in subs if s["done"])
        t["sub_total"] = len(subs)
    todos = db.get_todos(day)
    tsubs = db.get_todo_subtasks_for_day(day)
    for t in todos:
        st = tsubs.get(t["id"], [])
        t["subtasks"] = st
        t["sub_done"] = sum(1 for s in st if s["done"])
        t["sub_total"] = len(st)
    total = agg["total"] or 1

    breakdown = sorted(
        [{"label": c, "seconds": s, "human": _fmt_dur(s),
          "pct": round(s / total * 100)} for c, s in agg["by_cat"].items()],
        key=lambda x: -x["seconds"],
    )
    n_projects = len({(p or "").strip().lower() for (_a, p, _cat, is_work) in agg["by_proj"]
                      if is_work})
    n_apps = len(agg["by_app"])
    gen_ts = rep["generated_ts"] if rep else None
    return {
        "day": day,
        "generated": rep is not None,
        "engine": rep["engine"] if rep else None,
        "edited": bool(rep["edited"]) if rep else False,
        "changed_since_report": bool(gen_ts) and effective.changed_since(day, gen_ts),
        "ai_notes": (rep.get("ai_notes") if rep else None) or "",
        "generated_at": datetime.fromtimestamp(gen_ts).strftime("%I:%M %p").lstrip("0")
                        if gen_ts else None,
        "tasks": tasks,
        "todos": todos,
        "todos_done": sum(1 for t in todos if t["done"]),
        "stats": {
            "active": _fmt_dur(agg["total"]), "idle": _fmt_dur(agg["idle"]),
            "projects": n_projects, "apps": n_apps,
        },
        "breakdown": breakdown,
        "total_active": _fmt_dur(agg["total"]),
    }


@app.route("/api/report/<day>")
def report(day):
    return jsonify(_report_payload(_safe_day(day)))


@app.route("/api/report/generate", methods=["POST"])
def report_generate():
    data = _body()
    day = _safe_day(data.get("day"))
    # Once the user agreed to a simple report, there is no need to try the AI again.
    replace = data.get("replace_ai") is True
    result = generate_report(day, prefer_ai=not replace, replace_ai=replace)
    return jsonify({**_report_payload(day), "kept_ai": bool(result.get("kept_ai"))})


# ---- editable work-done tasks ----
@app.route("/api/report/<day>/task", methods=["POST"])
def report_task_add(day):
    day = _safe_day(day)
    data = _body()
    text = _clean_text(data.get("text"))
    status = data.get("status")
    if status not in VALID_STATUS:
        status = "done"
    subtasks = data.get("subtasks") or []
    if text:
        tid = db.add_report_task(day, text, status)
        for s in subtasks[:50]:
            st = _clean_text(s.get("text") if isinstance(s, dict) else s)
            if st:
                db.add_subtask(tid, st, bool(s.get("done")) if isinstance(s, dict) else False)
        rebuild_report_markdown(day)
    return jsonify(_report_payload(day))


# ---- sub-tasks ----
@app.route("/api/report/task/<int:task_id>/subtask", methods=["POST"])
def subtask_add(task_id):
    data = _body()
    text = _clean_text(data.get("text"))
    if text:
        db.add_subtask(task_id, text, bool(data.get("done")))
    return jsonify(_report_payload(data.get("day") or _today()))


@app.route("/api/report/subtask/<int:subtask_id>/toggle", methods=["POST"])
def subtask_toggle(subtask_id):
    data = _body()
    db.toggle_subtask(subtask_id, bool(data.get("done")))
    return jsonify(_report_payload(data.get("day") or _today()))


@app.route("/api/report/subtask/<int:subtask_id>", methods=["DELETE"])
def subtask_delete(subtask_id):
    db.delete_subtask(subtask_id)
    return jsonify(_report_payload(request.args.get("day") or _today()))


@app.route("/api/report/task/<int:task_id>", methods=["PUT"])
def report_task_edit(task_id):
    data = _body()
    text = _clean_text(data.get("text")) or None if data.get("text") is not None else None
    status = data.get("status")
    if status is not None and status not in VALID_STATUS:
        status = None
    db.update_report_task(task_id, text=text, status=status)
    day = data.get("day")
    if day:
        rebuild_report_markdown(day)
    return jsonify({"ok": True})


@app.route("/api/report/task/<int:task_id>", methods=["DELETE"])
def report_task_delete(task_id):
    db.delete_report_task(task_id)
    day = request.args.get("day")
    if day and __import__("summarizer").is_day(day):
        rebuild_report_markdown(day)
    return jsonify({"ok": True})


@app.route("/api/report/<day>/todo-task", methods=["POST"])
def report_todo_task(day):
    """Keep Work Done in sync with a todo: checking a todo adds it as a done
    task; unchecking removes the matching task."""
    day = _safe_day(day)
    data = _body()
    text = _clean_text(data.get("text"))
    if text:
        if data.get("done"):
            if not db.report_task_exists(day, text):
                db.add_report_task(day, text, "done")
        else:
            db.delete_report_tasks_by_text(day, text)
        rebuild_report_markdown(day)
    return jsonify(_report_payload(day))


# ---------------------------------------------------------------------------
# Plugins — pluggable integrations (Google Calendar first; more can be added).
# ---------------------------------------------------------------------------
@app.route("/api/plugins")
def plugins_list():
    import gcal
    return jsonify([
        {"id": "gcal", "name": "Google Calendar",
         "desc": "Sync your events, meetings and schedule.",
         "status": gcal.status(), "real": True},
        {"id": "slack", "name": "Slack",
         "desc": "Receive updates and notifications in Slack.", "placeholder": True},
        {"id": "notion", "name": "Notion",
         "desc": "Sync tasks and notes to your Notion workspace.", "placeholder": True},
        {"id": "github", "name": "GitHub",
         "desc": "Track commits, pull requests and activity.", "placeholder": True},
        {"id": "toggl", "name": "Toggl Track",
         "desc": "Import time entries and track productivity.", "placeholder": True},
    ])


@app.route("/api/plugins/gcal/events")
def gcal_events():
    import gcal
    return jsonify({"status": gcal.status(), "events": gcal.upcoming(12)})


@app.route("/api/meetings")
def meetings():
    import gcal
    return jsonify({"status": gcal.status(), "events": gcal.events()})


@app.route("/api/plugins/gcal/connect", methods=["POST"])
def gcal_connect():
    import gcal
    return jsonify(gcal.connect())


@app.route("/api/plugins/gcal/disconnect", methods=["POST"])
def gcal_disconnect():
    import gcal
    return jsonify(gcal.disconnect())


# ---------------------------------------------------------------------------
# Test tools (dashboard 🧪 Test tab) — try the app without waiting for a full
# day or juggling environment variables.
# ---------------------------------------------------------------------------
@app.route("/api/test/state")
def test_state():
    day = _today()
    acts = db.get_activity(day)
    return jsonify({
        "ignore_hours": bool(TRACKER.ignore_hours) if TRACKER else False,
        "lm_online": llm.is_online(),
        "activity_count": len(acts),
        "pending_upgrades": len(db.get_non_ai_report_days(llm.ENGINE_PREFIX)),
        "has_report": db.get_report(day) is not None,
    })


@app.route("/api/test/ignore-hours", methods=["POST"])
def test_ignore_hours():
    if TRACKER:
        TRACKER.ignore_hours = not TRACKER.ignore_hours
    return jsonify({"ignore_hours": bool(TRACKER.ignore_hours) if TRACKER else False})


def _seed_day(day, base_ts, samples, todos, generate=False):
    total = sum(s[4] for s in samples) + 5 * 60
    t = base_ts - total
    for app_name, title, cat, proj, dur in samples:
        db.add_activity(day, app_name, title, cat, proj, t, t + dur, 0)
        t += dur
        db.add_activity(day, "(idle)", "", "Idle", None, t, t + 60, 1)  # small gap
        t += 60
    for txt, done in todos:
        db.add_todo(txt, day)
    done_texts = {txt for txt, done in todos if done}
    if done_texts:
        for r in db.get_todos(day):
            if r["text"] in done_texts:
                db.toggle_todo(r["id"], True, base_ts)
    if generate:
        generate_report(day, prefer_ai=False)  # fast rule-based for seeded history


@app.route("/api/test/seed", methods=["POST"])
def test_seed():
    """Insert realistic sample sessions + todos for TODAY and a few previous
    days (with generated reports), so the whole dashboard — including the
    Reports history and carried-over todos — can be explored instantly."""
    now = time.time()
    day_secs = 86400

    today = _today()
    _seed_day(today, now, [
        ("Blender", "CityScene.blend - Blender", "3D / Modeling", "CityScene", 45 * 60),
        ("Unreal Engine", "OpenWorld - Unreal Editor", "Game Dev", "OpenWorld", 30 * 60),
        ("Brave", "How to bake lighting - YouTube - Brave", "Browser", "YouTube", 15 * 60),
        ("VS Code", "tracker.py - Visual Studio Code", "Coding", "tracker", 20 * 60),
        ("Claude", "Claude", "AI Assistant", None, 10 * 60),
    ], [("Finish CityScene lighting", False), ("Block out OpenWorld level", False)])

    # Previous days — with reports already generated so history is populated.
    prev = [
        (1, [
            ("Blender", "Artefact_01.blend - Blender", "3D / Modeling", "Artefact_01", 40 * 60),
            ("Blender", "Artefact_02.blend - Blender", "3D / Modeling", "Artefact_02", 35 * 60),
            ("Discord", "Team - Discord", "Communication", None, 20 * 60),
            ("Brave", "resume 3d artist - Google Search - Brave", "Browser", "Google Search", 15 * 60),
        ], [("Interview 3D artist", False), ("Check resumes of 3D artist", True),
            ("Correct museum artefacts", True)]),
        (2, [
            ("Unreal Engine", "MuseumExhibit - Unreal Editor", "Game Dev", "MuseumExhibit", 55 * 60),
            ("Brave", "2d to 3d video - YouTube - Brave", "Browser", "YouTube", 25 * 60),
            ("Photoshop", "concept_v2.psd - Photoshop", "2D / Design", "concept_v2", 20 * 60),
        ], [("Research 2D to 3D pipeline", True), ("Exhibit layout pass", True)]),
        (3, [
            ("Maya", "character_rig.mb - Maya", "3D / Modeling", "character_rig", 60 * 60),
            ("VS Code", "shader.hlsl - Visual Studio Code", "Coding", "shader", 30 * 60),
        ], [("Rig character", True), ("Write toon shader", False)]),
    ]
    from datetime import datetime as _dt, timedelta
    for offset, samples, todos in prev:
        d = (_dt.now() - timedelta(days=offset)).strftime("%Y-%m-%d")
        _seed_day(d, now - offset * day_secs, samples, todos, generate=True)

    return jsonify({"ok": True, "added": 4, "days_seeded": 1 + len(prev)})


@app.route("/api/test/upgrade", methods=["POST"])
def test_upgrade():
    online = llm.is_online()
    upgraded = upgrade_pending_reports() if online else []
    return jsonify({"lm_online": online, "upgraded": upgraded})


@app.route("/api/test/clear", methods=["POST"])
def test_clear():
    data = request.get_json(silent=True) or {}
    day = _safe_day(data.get("day"))
    db.clear_day(day, todos=bool(data.get("todos")))
    try:
        (REPORTS_DIR / f"{day}.md").unlink(missing_ok=True)   # day is validated
    except Exception:
        pass
    return jsonify({"ok": True, "cleared": day})


# ---------------------------------------------------------------------------
# Now playing (Windows media session) + cover-art theming
# ---------------------------------------------------------------------------
import nowplaying

# Extracting a palette means decoding the artwork, so it is done once per track
# and cached — the dashboard polls this endpoint every few seconds.
_np_cache = {"key": None, "palette": None, "art": None}
_NP_ACTIONS = {"playpause", "play", "pause", "next", "prev"}


def _np_palette(key):
    """Palette for the current track, decoding the artwork only when it changes."""
    if key and _np_cache["key"] == key:
        return _np_cache["palette"]
    art = nowplaying.artwork()
    palette = nowplaying.palette_for(art) if art else None
    _np_cache.update(key=key, palette=palette, art=art)
    return palette


@app.route("/api/nowplaying")
def api_nowplaying():
    snap = nowplaying.snapshot()
    track = snap.get("track")
    snap["palette"] = _np_palette(track["key"]) if track else None
    return jsonify(snap)


@app.route("/api/nowplaying/art")
def api_nowplaying_art():
    """Cover art for the current track.

    Keyed by ?k=<track key> purely so the browser caches per track; the bytes
    always come from whatever is playing now.
    """
    snap = nowplaying.snapshot()
    track = snap.get("track")
    if not track:
        return ("", 404)
    _np_palette(track["key"])                      # populates the art cache
    art = _np_cache["art"]
    if not art:
        return ("", 404)
    from flask import Response
    return Response(art, mimetype="image/jpeg", headers={
        "Cache-Control": "private, max-age=300",
    })


@app.route("/api/nowplaying/control", methods=["POST"])
def api_nowplaying_control():
    action = (_body().get("action") or "").strip().lower()
    if action not in _NP_ACTIONS:
        return jsonify({"ok": False, "error": "unknown action"}), 400
    return jsonify({"ok": nowplaying.control(action)})


# ---------------------------------------------------------------------------
# Research links
# ---------------------------------------------------------------------------
MAX_CATEGORY = 60


def _clean_category(v):
    return (v or "").strip()[:MAX_CATEGORY] or "Uncategorised"


@app.route("/api/links")
def api_links():
    return jsonify({"links": db.get_links(), "categories": db.link_categories()})


@app.route("/api/links", methods=["POST"])
def api_add_link():
    """Save a pasted URL, fetching its title/description/favicon first.

    The fetch is synchronous: it is one request the user explicitly triggered,
    it is time-boxed inside linkmeta, and doing it here means the row is
    complete the moment it is stored (no half-populated card, no retry queue).
    """
    import linkmeta
    data = _body()
    raw = (data.get("url") or "").strip()
    if not raw:
        return jsonify({"error": "No link provided."}), 400
    try:
        meta = linkmeta.fetch(raw)
    except linkmeta.UnsafeURL as e:
        return jsonify({"error": str(e)}), 400
    except Exception:
        return jsonify({"error": "Could not read that link."}), 400

    title = _clean_text(data.get("title")) or _clean_text(meta["title"])
    category = _clean_category(data.get("category"))
    now = time.time()
    db.add_link_category(category, now)      # keep typed-in categories declared
    db.add_link(
        meta["final_url"], title, _clean_text(meta["description"]),
        _clean_text(meta["site_name"]), category,
        meta["icon"], meta["icon_mime"], now,
        icon_dark=linkmeta.icon_is_dark(meta["icon"], meta["icon_mime"] or ""),
    )
    return jsonify({"links": db.get_links(), "categories": db.link_categories(),
                    "warning": meta["error"]})


@app.route("/api/links/<int:link_id>", methods=["POST"])
def api_update_link(link_id):
    data = _body()
    title = _clean_text(data.get("title")) if "title" in data else None
    category = _clean_category(data.get("category")) if "category" in data else None
    db.update_link(link_id, title or None, category)
    return jsonify({"links": db.get_links(), "categories": db.link_categories()})


@app.route("/api/links/<int:link_id>/delete", methods=["POST"])
def api_delete_link(link_id):
    db.delete_link(link_id)
    return jsonify({"links": db.get_links(), "categories": db.link_categories()})


ICON_RETRY_AFTER = 15 * 60      # seconds; a dead host is not worth re-hitting sooner


@app.route("/api/links/icons/retry", methods=["POST"])
def api_retry_link_icons():
    """Re-attempt favicons that failed to download.

    Called when the Links tab is opened, so a favicon lost to a network blip
    fixes itself on the next visit. Rate-limited per link via icon_tried_ts:
    a site that simply has no favicon must not be re-fetched every time the
    tab is shown. Failures are stamped too, so they back off the same way.
    """
    import linkmeta
    now = time.time()
    pending = db.links_missing_icons(now - ICON_RETRY_AFTER)
    fixed = 0
    for row in pending[:8]:                 # cap the work in one request
        try:
            meta = linkmeta.fetch(row["url"])
            icon, mime = meta["icon"], meta["icon_mime"]
        except Exception:
            icon, mime = None, None
        db.set_link_icon(row["id"], icon, mime,
                         linkmeta.icon_is_dark(icon, mime or "") if icon else 0,
                         now)
        if icon:
            fixed += 1
    return jsonify({"checked": len(pending[:8]), "fixed": fixed,
                    "links": db.get_links(), "categories": db.link_categories()})


@app.route("/api/links/categories", methods=["POST"])
def api_add_link_category():
    name = _clean_category(_body().get("name"))
    if name == "Uncategorised" and not (_body().get("name") or "").strip():
        return jsonify({"error": "Give the category a name."}), 400
    db.add_link_category(name, time.time())
    return jsonify({"links": db.get_links(), "categories": db.link_categories()})


@app.route("/api/links/categories/rename", methods=["POST"])
def api_rename_link_category():
    data = _body()
    old = (data.get("from") or "").strip()
    new = _clean_category(data.get("to"))
    if not old or not (data.get("to") or "").strip():
        return jsonify({"error": "Give the category a name."}), 400
    if old != new:
        db.rename_link_category(old, new, time.time())
    return jsonify({"links": db.get_links(), "categories": db.link_categories()})


@app.route("/api/links/categories/delete", methods=["POST"])
def api_delete_link_category():
    name = (_body().get("name") or "").strip()
    if not name:
        return jsonify({"error": "No category given."}), 400
    moved = db.delete_link_category(name, ts=time.time())
    return jsonify({"links": db.get_links(), "categories": db.link_categories(),
                    "moved": moved})


@app.route("/api/links/<int:link_id>/icon")
def api_link_icon(link_id):
    """Favicon bytes captured when the link was saved. Served from the DB so
    rendering the page never reaches out to a third-party host."""
    icon, mime = db.get_link_icon(link_id)
    if not icon:
        return ("", 404)
    from flask import Response
    return Response(icon, mimetype=mime,
                    headers={"Cache-Control": "private, max-age=86400"})


# ---------------------------------------------------------------------------
# Notes (LAN capture scratchpad)
# ---------------------------------------------------------------------------
MAX_NOTE = 2000


@app.route("/m")
def capture_page():
    """The phone-facing page. Deliberately self-contained: /static is not a
    capture path, so it must not depend on the dashboard's CSS or JS.

    Serving it also drops the token into a cookie. That is what makes the page
    survive a reload or a bookmark: the guard runs before any JavaScript, so a
    navigation has to carry the token by itself, and a cookie is the only store
    the browser sends automatically.
    """
    import lan
    resp = make_response(render_template("capture.html"))
    resp.set_cookie(lan.COOKIE, lan.token(), max_age=60 * 60 * 24 * 365,
                    samesite="Lax", path="/")
    return resp


@app.route("/ca")
def download_ca():
    """Hand the local CA to the phone so it can trust the HTTPS capture page.

    Served over plain http on purpose: this is the bootstrap step, before the
    phone trusts anything. Only the public certificate is exposed here — the
    CA private key never leaves data/.
    """
    import lan, tlscert
    if not tlscert.CA_CERT.exists():
        return jsonify({"error": "no certificate generated"}), 404
    resp = make_response(tlscert.CA_CERT.read_bytes())
    # iOS only offers "install profile" for this content type.
    resp.headers["Content-Type"] = "application/x-x509-ca-cert"
    resp.headers["Content-Disposition"] = 'attachment; filename="ActivityTracker-CA.crt"'
    return resp


@app.route("/api/notes")
def api_notes():
    from config import NOTE_KEEP
    return jsonify({"notes": db.get_notes(NOTE_KEEP), "keep": NOTE_KEEP})


@app.route("/api/notes", methods=["POST"])
def api_add_note():
    from config import NOTE_KEEP
    data = _body()
    text = (data.get("text") or "").strip()[:MAX_NOTE]
    if not text:
        return jsonify({"error": "Nothing to save."}), 400
    src = "phone" if request.host.split(":")[0].lower() not in _LOCAL_HOSTS else "desktop"
    db.add_note(text, src, time.time(), NOTE_KEEP)
    return jsonify({"notes": db.get_notes(NOTE_KEEP), "ok": True})


@app.route("/api/notes/<int:note_id>/delete", methods=["POST"])
def api_delete_note(note_id):
    from config import NOTE_KEEP
    db.delete_note(note_id)
    return jsonify({"notes": db.get_notes(NOTE_KEEP)})


@app.route("/api/notes/clear", methods=["POST"])
def api_clear_notes():
    db.clear_notes()
    return jsonify({"notes": []})


@app.route("/api/lan/pair")
def api_lan_pair():
    """Pairing details for the dashboard. Not under /api/notes on purpose, so
    this stays localhost-only even for a device holding the token."""
    import lan
    import tlscert
    return jsonify({"enabled": lan.enabled(), "url": lan.capture_url(),
                    "secure_url": lan.capture_url(secure=True),
                    "ca_url": lan.ca_url(), "ip": lan.lan_ip(),
                    "tls": tlscert.SRV_CERT.exists(),
                    "listening": _LISTEN_HOST == "0.0.0.0"})


@app.route("/api/lan/toggle", methods=["POST"])
def api_lan_toggle():
    """Flip LAN capture. Not a capture path, so only the desktop can call it."""
    import lan
    want = bool(_body().get("enabled"))
    lan.set_enabled(want)
    return jsonify({"enabled": lan.enabled(), "url": lan.capture_url(),
                    "listening": _LISTEN_HOST == "0.0.0.0",
                    "restart_required": want != (_LISTEN_HOST == "0.0.0.0")})


_LISTEN_HOST = None


def run():
    from config import HOST, PORT
    import lan
    global _LISTEN_HOST
    # Listening on every interface is what lets a phone reach /m at all, so it
    # is tied to the same opt-in switch and nothing else changes.
    host = "0.0.0.0" if lan.enabled() else HOST
    _LISTEN_HOST = host

    # Two listeners when LAN capture is on: plain http keeps the desktop
    # dashboard and the certificate download working, https carries the
    # capture page so the phone can be granted a microphone. Same Flask app,
    # same guard — only the transport differs.
    if lan.enabled():
        import threading
        import tlscert
        pair = tlscert.ensure(lan.lan_ip())
        if pair:
            def _tls():
                try:
                    app.run(host="0.0.0.0", port=lan.TLS_PORT, threaded=True,
                            use_reloader=False, ssl_context=pair)
                except Exception as e:
                    print(f"[lan] https listener failed: {e}")
            threading.Thread(target=_tls, daemon=True).start()

    app.run(host=host, port=PORT, threaded=True, use_reloader=False)
