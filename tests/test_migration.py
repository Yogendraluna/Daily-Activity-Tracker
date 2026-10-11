import shutil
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
