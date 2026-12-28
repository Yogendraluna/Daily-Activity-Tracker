"""SQLite storage layer. Safe for use across the tracker, scheduler and
Flask threads by opening a short-lived connection per operation (WAL mode)."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from config import DATA_DIR, DB_PATH


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    finally:
        conn.close()


def backup_database(keep=10):
    """Take a consistent snapshot of the DB (via SQLite's backup API, so it's
    safe even with WAL active) into data/backups/, keeping the last `keep`.
    Runs on startup so an update/migration can never lose todo/report data."""
    if not DB_PATH.exists():
        return
    bdir = DATA_DIR / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = bdir / f"activity-{stamp}.db"
    try:
        src = sqlite3.connect(DB_PATH)
        dst = sqlite3.connect(dest)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
    except Exception as e:
        print(f"[db] backup failed: {e}")
        return
    for old in sorted(bdir.glob("activity-*.db"))[:-keep]:
        try:
            old.unlink()
        except Exception:
            pass


def init_db():
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS activity (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                day       TEXT    NOT NULL,
                app       TEXT    NOT NULL,
                title     TEXT,
                category  TEXT,
                project   TEXT,
                url       TEXT,
                path      TEXT,
                source    TEXT,
                topic     TEXT,
                start_ts  REAL    NOT NULL,
                end_ts    REAL    NOT NULL,
                duration  INTEGER NOT NULL,
                is_idle   INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_activity_day ON activity(day);

            CREATE TABLE IF NOT EXISTS todos (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                text         TEXT    NOT NULL,
                done         INTEGER NOT NULL DEFAULT 0,
                created_day  TEXT    NOT NULL,
                active_day   TEXT    NOT NULL,
                done_ts      REAL,
                carried      INTEGER NOT NULL DEFAULT 0,
                sort         INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_todos_active ON todos(active_day);

            CREATE TABLE IF NOT EXISTS reports (
                day          TEXT PRIMARY KEY,
                generated_ts REAL,
                markdown     TEXT,
                engine       TEXT,
                ai_notes     TEXT,
                edited       INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS report_tasks (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                day    TEXT    NOT NULL,
                seq    INTEGER NOT NULL DEFAULT 0,
                text   TEXT    NOT NULL,
                status TEXT    NOT NULL DEFAULT 'done'
            );
            CREATE INDEX IF NOT EXISTS idx_report_tasks_day ON report_tasks(day);

            CREATE TABLE IF NOT EXISTS report_subtasks (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                seq     INTEGER NOT NULL DEFAULT 0,
                text    TEXT    NOT NULL,
                done    INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_subtasks_task ON report_subtasks(task_id);

            CREATE TABLE IF NOT EXISTS todo_subtasks (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                todo_id INTEGER NOT NULL,
                seq     INTEGER NOT NULL DEFAULT 0,
                text    TEXT    NOT NULL,
                done    INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_todosubs_todo ON todo_subtasks(todo_id);

            CREATE TABLE IF NOT EXISTS meta (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            /* User settings, values as JSON. See settings.py. */
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            /* The user's corrections and rules, beside the recording and never
               in it: see rules.py. `changes` is JSON holding only what was
               changed. */
            CREATE TABLE IF NOT EXISTS corrections (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                day        TEXT NOT NULL,
                changes    TEXT NOT NULL,
                created_ts REAL NOT NULL,
                undone_ts  REAL,
                reset_ts   REAL             -- last time entries were taken out
            );
            CREATE INDEX IF NOT EXISTS idx_corrections_day ON corrections(day);

            CREATE TABLE IF NOT EXISTS correction_items (
                correction_id INTEGER NOT NULL,
                activity_id   INTEGER NOT NULL,
                PRIMARY KEY (correction_id, activity_id)
            );
            CREATE INDEX IF NOT EXISTS idx_correction_items_activity
                ON correction_items(activity_id);

            CREATE TABLE IF NOT EXISTS rules (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                app              TEXT,
                title_contains   TEXT,
                site             TEXT,
                detected_project TEXT,
                changes          TEXT NOT NULL,
                from_day         TEXT,      -- NULL = all past days too
                until_day        TEXT,      -- first day it no longer applies
                created_ts       REAL NOT NULL,
                updated_ts       REAL NOT NULL,
                removed_ts       REAL       -- set = applies nowhere
            );

            CREATE TABLE IF NOT EXISTS day_reviews (
                day         TEXT PRIMARY KEY,
                reviewed_ts REAL NOT NULL
            );

            /* Research links. The favicon is stored as bytes rather than as a
               remote URL so the dashboard never phones a third-party server
               while rendering — same reasoning as the cached album art, and it
               keeps saved links working offline. */
            CREATE TABLE IF NOT EXISTS links (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                url         TEXT    NOT NULL,
                title       TEXT    NOT NULL,
                description TEXT,
                site_name   TEXT,
                category    TEXT    NOT NULL DEFAULT 'Uncategorised',
                icon        BLOB,
                icon_mime   TEXT,
                created_ts  REAL    NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_links_cat ON links(category);

            /* Notes captured from another device on the LAN (phone dictation)
               or typed on the dashboard. A rolling buffer, not an archive —
               trimmed to the newest NOTE_KEEP so it stays a scratchpad. */
            CREATE TABLE IF NOT EXISTS notes (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                text       TEXT    NOT NULL,
                source     TEXT    NOT NULL DEFAULT 'phone',
                created_ts REAL    NOT NULL
            );

            /* Categories are their own rows, not just a string on each link, so
               one can exist while empty — otherwise "create a category" has
               nowhere to live until a link happens to use it, and renaming an
               empty one is impossible. NOCASE keeps "3D" and "3d" from becoming
               two piles of the same thing. */
            CREATE TABLE IF NOT EXISTS link_categories (
                name       TEXT PRIMARY KEY COLLATE NOCASE,
                created_ts REAL NOT NULL
            );
            """
        )
        # Migrations for databases created before these columns existed.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(reports)")}
        if "ai_notes" not in cols:
            conn.execute("ALTER TABLE reports ADD COLUMN ai_notes TEXT")
        if "edited" not in cols:
            conn.execute("ALTER TABLE reports ADD COLUMN edited INTEGER NOT NULL DEFAULT 0")
        acols = {r["name"] for r in conn.execute("PRAGMA table_info(activity)")}
        if "url" not in acols:
            conn.execute("ALTER TABLE activity ADD COLUMN url TEXT")
        if "path" not in acols:
            # Full path of the file being worked on, when the watcher saw one.
            conn.execute("ALTER TABLE activity ADD COLUMN path TEXT")
        if "source" not in acols:
            # How `project` was derived: 'path' (a real file write) or 'title'
            # (the window-title heuristic). NULL means pre-watcher.
            conn.execute("ALTER TABLE activity ADD COLUMN source TEXT")
        if "topic" not in acols:
            # Research topic for browser pages not linked to a project, shown as
            # "Learning: <topic>". NULL on every other row.
            conn.execute("ALTER TABLE activity ADD COLUMN topic TEXT")
        lcols = {r["name"] for r in conn.execute("PRAGMA table_info(links)")}
        if "icon_dark" not in lcols:
            # Whether the icon is a dark glyph, so the UI can plate it.
            conn.execute("ALTER TABLE links ADD COLUMN icon_dark INTEGER NOT NULL DEFAULT 0")
        if "icon_tried_ts" not in lcols:
            # Last favicon attempt, so a retry can be rate-limited instead of
            # re-hitting a dead host on every single page visit.
            conn.execute("ALTER TABLE links ADD COLUMN icon_tried_ts REAL")


# ---------------------------------------------------------------------------
# meta helpers
# ---------------------------------------------------------------------------
def meta_get(key, default=None):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def meta_set(key, value):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


# ---------------------------------------------------------------------------
# activity
# ---------------------------------------------------------------------------
def add_activity(day, app, title, category, project, start_ts, end_ts, is_idle,
                 url=None, path=None, source=None, topic=None):
    duration = max(0, int(round(end_ts - start_ts)))
    if duration <= 0:
        return
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO activity
               (day, app, title, category, project, url, path, source, topic,
                start_ts, end_ts, duration, is_idle)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (day, app, title, category, project, url, path, source, topic,
             start_ts, end_ts, duration, int(is_idle)),
        )


def get_activity(day):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM activity WHERE day=? ORDER BY start_ts", (day,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_activity_between(first_day, last_day):
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM activity WHERE day BETWEEN ? AND ? ORDER BY start_ts",
            (first_day, last_day))]


def get_days_with_data():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT day FROM activity UNION "
            "SELECT DISTINCT day FROM reports ORDER BY day DESC"
        ).fetchall()
        return [r["day"] for r in rows]


# ---------------------------------------------------------------------------
# todos
# ---------------------------------------------------------------------------
def add_todo(text, day):
    with get_conn() as conn:
        cur = conn.execute(
            "SELECT COALESCE(MAX(sort), 0) + 1 AS s FROM todos WHERE active_day=?",
            (day,),
        )
        nxt = cur.fetchone()["s"]
        cur = conn.execute(
            "INSERT INTO todos(text, created_day, active_day, sort) VALUES(?,?,?,?)",
            (text, day, day, nxt),
        )
        return cur.lastrowid


def toggle_todo(todo_id, done, ts):
    with get_conn() as conn:
        conn.execute(
            "UPDATE todos SET done=?, done_ts=? WHERE id=?",
            (int(done), ts if done else None, todo_id),
        )
        # Keep sub-tasks consistent when the parent is checked/unchecked directly.
        if conn.execute("SELECT 1 FROM todo_subtasks WHERE todo_id=? LIMIT 1",
                        (todo_id,)).fetchone():
            conn.execute("UPDATE todo_subtasks SET done=? WHERE todo_id=?",
                         (int(done), todo_id))


def edit_todo(todo_id, text):
    with get_conn() as conn:
        conn.execute("UPDATE todos SET text=? WHERE id=?", (text, todo_id))


def delete_todo(todo_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM todo_subtasks WHERE todo_id=?", (todo_id,))
        conn.execute("DELETE FROM todos WHERE id=?", (todo_id,))


# ---- todo sub-tasks (auto-complete + progress, mirrors report sub-tasks) ----
def get_todo_subtasks_for_day(day):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT s.* FROM todo_subtasks s JOIN todos t ON s.todo_id=t.id "
            "WHERE t.active_day=? ORDER BY s.seq, s.id", (day,)
        ).fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["todo_id"], []).append(dict(r))
    return out


def add_todo_subtask(todo_id, text, done=0):
    with get_conn() as conn:
        nxt = conn.execute(
            "SELECT COALESCE(MAX(seq),0)+1 AS s FROM todo_subtasks WHERE todo_id=?",
            (todo_id,)).fetchone()["s"]
        conn.execute(
            "INSERT INTO todo_subtasks(todo_id, seq, text, done) VALUES(?,?,?,?)",
            (todo_id, nxt, text, int(done)))
    _recompute_todo_done(todo_id)


def toggle_todo_subtask(subtask_id, done):
    with get_conn() as conn:
        row = conn.execute("SELECT todo_id FROM todo_subtasks WHERE id=?",
                           (subtask_id,)).fetchone()
        conn.execute("UPDATE todo_subtasks SET done=? WHERE id=?",
                     (int(done), subtask_id))
    if row:
        _recompute_todo_done(row["todo_id"])


def delete_todo_subtask(subtask_id):
    with get_conn() as conn:
        row = conn.execute("SELECT todo_id FROM todo_subtasks WHERE id=?",
                           (subtask_id,)).fetchone()
        conn.execute("DELETE FROM todo_subtasks WHERE id=?", (subtask_id,))
    if row:
        _recompute_todo_done(row["todo_id"])


def _recompute_todo_done(todo_id):
    """All sub-tasks done -> parent todo done; otherwise not done."""
    import time as _t
    with get_conn() as conn:
        subs = conn.execute("SELECT done FROM todo_subtasks WHERE todo_id=?",
                            (todo_id,)).fetchall()
        if not subs:
            return
        all_done = all(s["done"] for s in subs)
        conn.execute("UPDATE todos SET done=?, done_ts=? WHERE id=?",
                     (int(all_done), _t.time() if all_done else None, todo_id))


def todo_is_done(todo_id):
    with get_conn() as conn:
        row = conn.execute("SELECT done, text FROM todos WHERE id=?", (todo_id,)).fetchone()
        return dict(row) if row else None


def get_todos(day):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM todos WHERE active_day=? ORDER BY done, sort, id", (day,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_todos():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM todos ORDER BY active_day DESC, done, sort, id"
        ).fetchall()
        return [dict(r) for r in rows]


def carry_over_todos(today):
    """Move unfinished todos from previous days onto `today`."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE todos SET active_day=?, carried=1 "
            "WHERE done=0 AND active_day < ?",
            (today, today),
        )


# ---------------------------------------------------------------------------
# reports  (structured: a reports row + editable report_tasks rows)
# ---------------------------------------------------------------------------
def save_report(day, markdown, engine, ts, ai_notes=None, tasks=None,
                reset_edited=True):
    """Persist a generated report. `tasks` (list of {text, status}) replaces the
    day's task rows. reset_edited=True marks it fresh/AI (clears the edited flag)."""
    with get_conn() as conn:
        edited_clause = ", edited=0" if reset_edited else ""
        conn.execute(
            "INSERT INTO reports(day, generated_ts, markdown, engine, ai_notes, edited) "
            "VALUES(?,?,?,?,?,0) "
            "ON CONFLICT(day) DO UPDATE SET markdown=excluded.markdown, "
            "generated_ts=excluded.generated_ts, engine=excluded.engine, "
            f"ai_notes=excluded.ai_notes{edited_clause}",
            (day, ts, markdown, engine, ai_notes),
        )
        if tasks is not None:
            conn.execute(
                "DELETE FROM report_subtasks WHERE task_id IN "
                "(SELECT id FROM report_tasks WHERE day=?)", (day,))
            conn.execute("DELETE FROM report_tasks WHERE day=?", (day,))
            for i, t in enumerate(tasks, 1):
                conn.execute(
                    "INSERT INTO report_tasks(day, seq, text, status) VALUES(?,?,?,?)",
                    (day, i, t.get("text", ""), t.get("status", "done")),
                )


def get_report(day):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM reports WHERE day=?", (day,)).fetchone()
        return dict(row) if row else None


def get_report_tasks(day):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM report_tasks WHERE day=? ORDER BY seq, id", (day,)
        ).fetchall()
        return [dict(r) for r in rows]


def add_report_task(day, text, status="done"):
    with get_conn() as conn:
        nxt = conn.execute(
            "SELECT COALESCE(MAX(seq),0)+1 AS s FROM report_tasks WHERE day=?", (day,)
        ).fetchone()["s"]
        cur = conn.execute(
            "INSERT INTO report_tasks(day, seq, text, status) VALUES(?,?,?,?)",
            (day, nxt, text, status),
        )
        conn.execute("UPDATE reports SET edited=1 WHERE day=?", (day,))
        return cur.lastrowid


def update_report_task(task_id, text=None, status=None):
    with get_conn() as conn:
        row = conn.execute("SELECT day FROM report_tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            return
        if text is not None:
            conn.execute("UPDATE report_tasks SET text=? WHERE id=?", (text, task_id))
        if status is not None:
            conn.execute("UPDATE report_tasks SET status=? WHERE id=?", (status, task_id))
        conn.execute("UPDATE reports SET edited=1 WHERE day=?", (row["day"],))


def delete_report_task(task_id):
    with get_conn() as conn:
        row = conn.execute("SELECT day FROM report_tasks WHERE id=?", (task_id,)).fetchone()
        conn.execute("DELETE FROM report_subtasks WHERE task_id=?", (task_id,))
        conn.execute("DELETE FROM report_tasks WHERE id=?", (task_id,))
        if row:
            conn.execute("UPDATE reports SET edited=1 WHERE day=?", (row["day"],))


# ---- sub-tasks (belong to a report_task) ----
def get_subtasks_for_day(day):
    """All sub-tasks for a day's tasks, keyed by task_id."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT s.* FROM report_subtasks s JOIN report_tasks t ON s.task_id=t.id "
            "WHERE t.day=? ORDER BY s.seq, s.id", (day,)
        ).fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["task_id"], []).append(dict(r))
    return out


def add_subtask(task_id, text, done=0):
    with get_conn() as conn:
        nxt = conn.execute(
            "SELECT COALESCE(MAX(seq),0)+1 AS s FROM report_subtasks WHERE task_id=?",
            (task_id,)).fetchone()["s"]
        conn.execute(
            "INSERT INTO report_subtasks(task_id, seq, text, done) VALUES(?,?,?,?)",
            (task_id, nxt, text, int(done)))
    _recompute_task_status(task_id)


def toggle_subtask(subtask_id, done):
    with get_conn() as conn:
        row = conn.execute("SELECT task_id FROM report_subtasks WHERE id=?",
                           (subtask_id,)).fetchone()
        conn.execute("UPDATE report_subtasks SET done=? WHERE id=?",
                     (int(done), subtask_id))
    if row:
        _recompute_task_status(row["task_id"])


def delete_subtask(subtask_id):
    with get_conn() as conn:
        row = conn.execute("SELECT task_id FROM report_subtasks WHERE id=?",
                           (subtask_id,)).fetchone()
        conn.execute("DELETE FROM report_subtasks WHERE id=?", (subtask_id,))
    if row:
        _recompute_task_status(row["task_id"])


def _recompute_task_status(task_id):
    """Auto-complete + progress: derive the parent task's status from its
    sub-tasks (all done -> done, none -> pending, some -> in_progress)."""
    with get_conn() as conn:
        subs = conn.execute(
            "SELECT done FROM report_subtasks WHERE task_id=?", (task_id,)).fetchall()
        if not subs:
            return
        done = sum(1 for s in subs if s["done"])
        status = "done" if done == len(subs) else ("pending" if done == 0 else "in_progress")
        row = conn.execute("SELECT day FROM report_tasks WHERE id=?", (task_id,)).fetchone()
        conn.execute("UPDATE report_tasks SET status=? WHERE id=?", (status, task_id))
        if row:
            conn.execute("UPDATE reports SET edited=1 WHERE day=?", (row["day"],))


def report_task_exists(day, text):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM report_tasks WHERE day=? AND text=? LIMIT 1", (day, text)
        ).fetchone()
        return row is not None


def delete_report_tasks_by_text(day, text):
    with get_conn() as conn:
        conn.execute("DELETE FROM report_tasks WHERE day=? AND text=?", (day, text))
        conn.execute("UPDATE reports SET edited=1 WHERE day=?", (day,))


def clear_day(day, todos=False):
    """Remove a day's activity + report (and optionally its todos). Used by the
    dashboard's Test tools to reset a day for re-testing."""
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM correction_items WHERE correction_id IN "
            "(SELECT id FROM corrections WHERE day=?)", (day,))
        conn.execute("DELETE FROM corrections WHERE day=?", (day,))
        conn.execute("DELETE FROM day_reviews WHERE day=?", (day,))
        conn.execute("DELETE FROM activity WHERE day=?", (day,))
        conn.execute("DELETE FROM reports WHERE day=?", (day,))
        conn.execute(
            "DELETE FROM report_subtasks WHERE task_id IN "
            "(SELECT id FROM report_tasks WHERE day=?)", (day,))
        conn.execute("DELETE FROM report_tasks WHERE day=?", (day,))
        conn.execute("DELETE FROM meta WHERE key='auto_report_day'")
        if todos:
            conn.execute(
                "DELETE FROM todo_subtasks WHERE todo_id IN "
                "(SELECT id FROM todos WHERE active_day=?)", (day,))
            conn.execute("DELETE FROM todos WHERE active_day=?", (day,))


def get_non_ai_report_days(prefix):
    """Days whose report was NOT model-produced AND has not been hand-edited —
    the only candidates the background pass may upgrade."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT day FROM reports WHERE edited=0 AND "
            "(engine IS NULL OR engine NOT LIKE ?) ORDER BY day",
            (prefix + "%",),
        ).fetchall()
        return [r["day"] for r in rows]


# ---------------------------------------------------------------------------
# research links
# ---------------------------------------------------------------------------
def add_link(url, title, description, site_name, category, icon, icon_mime, ts,
             icon_dark=0):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO links (url, title, description, site_name, category, "
            "icon, icon_mime, icon_dark, created_ts, icon_tried_ts) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (url, title, description, site_name, category, icon, icon_mime,
             int(icon_dark), ts, ts),
        )
        return cur.lastrowid


def set_link_icon(link_id, icon, icon_mime, icon_dark, ts):
    """Store (or re-store) a favicon. Always stamps icon_tried_ts, including on
    failure, so the retry pass can back off instead of looping."""
    with get_conn() as conn:
        if icon:
            conn.execute(
                "UPDATE links SET icon=?, icon_mime=?, icon_dark=?, icon_tried_ts=? "
                "WHERE id=?", (icon, icon_mime, int(icon_dark), ts, link_id))
        else:
            conn.execute("UPDATE links SET icon_tried_ts=? WHERE id=?", (ts, link_id))


def links_missing_icons(before_ts):
    """Links with no favicon that have not been retried since `before_ts`."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, url FROM links WHERE icon IS NULL "
            "AND (icon_tried_ts IS NULL OR icon_tried_ts < ?)", (before_ts,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_links():
    """Every saved link, newest first. The icon BLOB is deliberately excluded —
    it is served separately by /api/links/<id>/icon so the list payload stays
    small and the browser can cache each icon on its own."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, url, title, description, site_name, category, "
            "created_ts, icon_dark, icon IS NOT NULL AS has_icon "
            "FROM links ORDER BY created_ts DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_link(link_id):
    with get_conn() as conn:
        r = conn.execute(
            "SELECT id, url, title, description, site_name, category, created_ts "
            "FROM links WHERE id=?", (link_id,)).fetchone()
        return dict(r) if r else None


def get_link_icon(link_id):
    with get_conn() as conn:
        r = conn.execute("SELECT icon, icon_mime FROM links WHERE id=?",
                         (link_id,)).fetchone()
        if not r or r["icon"] is None:
            return None, None
        return r["icon"], (r["icon_mime"] or "image/x-icon")


def update_link(link_id, title=None, category=None):
    sets, args = [], []
    if title is not None:
        sets.append("title=?"); args.append(title)
    if category is not None:
        sets.append("category=?"); args.append(category)
    if not sets:
        return
    args.append(link_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE links SET {', '.join(sets)} WHERE id=?", args)


def delete_link(link_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM links WHERE id=?", (link_id,))


def link_categories():
    """Every category that should be shown: the declared ones plus any still
    referenced by a link. The union matters because links saved before the
    categories table existed (or imported another way) must not vanish from
    the picker just because nobody declared them."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name FROM link_categories "
            "UNION SELECT DISTINCT category FROM links "
            "ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [r["name"] for r in rows]


def add_link_category(name, ts):
    """Declare a category. Idempotent — re-adding an existing name is a no-op
    rather than an error, so the caller never has to check first."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO link_categories (name, created_ts) VALUES (?, ?) "
            "ON CONFLICT(name) DO NOTHING", (name, ts))


def rename_link_category(old, new, ts):
    """Rename a category and carry every link across in one transaction.

    Renaming onto an existing name merges the two, which is the useful
    behaviour when fixing a near-duplicate ("3d" -> "3D").
    """
    with get_conn() as conn:
        conn.execute("DELETE FROM link_categories WHERE name=?", (old,))
        conn.execute(
            "INSERT INTO link_categories (name, created_ts) VALUES (?, ?) "
            "ON CONFLICT(name) DO NOTHING", (new, ts))
        conn.execute("UPDATE links SET category=? WHERE category=?", (new, old))


def delete_link_category(name, fallback="Uncategorised", ts=None):
    """Drop a category. Its links are re-filed rather than deleted — losing
    saved research because a folder was removed would be indefensible."""
    with get_conn() as conn:
        moved = conn.execute("SELECT COUNT(*) c FROM links WHERE category=?",
                             (name,)).fetchone()["c"]
        if moved:
            conn.execute(
                "INSERT INTO link_categories (name, created_ts) VALUES (?, ?) "
                "ON CONFLICT(name) DO NOTHING", (fallback, ts or 0))
            conn.execute("UPDATE links SET category=? WHERE category=?",
                         (fallback, name))
        conn.execute("DELETE FROM link_categories WHERE name=?", (name,))
        return moved


# ---------------------------------------------------------------------------
# notes (LAN capture scratchpad)
# ---------------------------------------------------------------------------
def add_note(text, source, ts, keep):
    """Store a note and drop anything past the newest `keep`.

    Trimming happens on write rather than on read so the table cannot grow
    unbounded from a device left dictating into it.
    """
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO notes (text, source, created_ts) VALUES (?,?,?)",
            (text, source, ts))
        conn.execute(
            "DELETE FROM notes WHERE id NOT IN "
            "(SELECT id FROM notes ORDER BY created_ts DESC, id DESC LIMIT ?)",
            (keep,))
        return cur.lastrowid


def get_notes(limit=50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, text, source, created_ts FROM notes "
            "ORDER BY created_ts DESC, id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def delete_note(note_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM notes WHERE id=?", (note_id,))


def clear_notes():
    with get_conn() as conn:
        conn.execute("DELETE FROM notes")
