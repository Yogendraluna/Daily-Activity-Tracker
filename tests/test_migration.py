import sqlite3

import database


def _cols(path, table):
    conn = sqlite3.connect(path)
    try:
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    finally:
        conn.close()


def test_migration_adds_columns_to_a_fresh_db(tmp_path, monkeypatch):
    db = tmp_path / "fresh.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    cols = _cols(str(db), "activity")
    assert "path" in cols
    assert "source" in cols


def test_migration_preserves_existing_rows(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    database.add_activity("1999-01-01", "Blender", "t", "3D / Modeling",
                          "Old Project", 1000.0, 1060.0, 0)
    before = database.get_activity("1999-01-01")
    assert len(before) == 1

    database.init_db()                       # idempotent re-run
    after = database.get_activity("1999-01-01")
    assert len(after) == 1
    assert after[0]["project"] == "Old Project"
    assert after[0]["source"] is None        # historic rows stay unmarked


def test_add_activity_stores_path_and_source(tmp_path, monkeypatch):
    db = tmp_path / "x.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    database.add_activity("1999-01-02", "Blender", "t", "3D / Modeling",
                          "Beetle Car", 1000.0, 1060.0, 0,
                          path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend",
                          source="path")
    row = database.get_activity("1999-01-02")[0]
    assert row["source"] == "path"
    assert row["path"].endswith("car.blend")


def test_migration_adds_path_and_source_to_a_pre_branch_table(tmp_path, monkeypatch):
    """The other tests build their DB with init_db(), whose CREATE TABLE already
    has these columns, so the ALTER branch was never entered. Here the table is
    the pre-branch shape, written by hand."""
    db = tmp_path / "pre_branch.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        """CREATE TABLE activity (
               id        INTEGER PRIMARY KEY AUTOINCREMENT,
               day       TEXT    NOT NULL,
               app       TEXT    NOT NULL,
               title     TEXT,
               category  TEXT,
               project   TEXT,
               url       TEXT,
               start_ts  REAL    NOT NULL,
               end_ts    REAL    NOT NULL,
               duration  INTEGER NOT NULL,
               is_idle   INTEGER NOT NULL DEFAULT 0
           )""")
    conn.executemany(
        "INSERT INTO activity (day, app, title, category, project, url,"
        " start_ts, end_ts, duration, is_idle) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [("1999-01-01", "Blender", "a", "3D / Modeling", "Old", None,
          1000.0, 1060.0, 60, 0),
         ("1999-01-01", "Chrome", "b", "Research", None, "http://x",
          1060.0, 1100.0, 40, 0)])
    conn.commit()
    conn.close()
    assert not {"path", "source"} & _cols(str(db), "activity")

    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    assert {"path", "source"} <= _cols(str(db), "activity")

    def rows():
        c = sqlite3.connect(str(db))
        c.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in
                    c.execute("SELECT * FROM activity ORDER BY id")]
        finally:
            c.close()

    first = rows()
    assert [r["project"] for r in first] == ["Old", None]
    assert [r["duration"] for r in first] == [60, 40]
    assert [r["url"] for r in first] == [None, "http://x"]
    assert all(r["source"] is None and r["path"] is None for r in first)

    cols_before = _cols(str(db), "activity")
    database.init_db()                       # second run changes nothing
    assert rows() == first
    assert _cols(str(db), "activity") == cols_before
