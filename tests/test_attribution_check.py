import database
from tools import attribution_check


def _seed(tmp_path, monkeypatch):
    tmp_db = tmp_path / "activity.db"
    monkeypatch.setattr(database, "DB_PATH", str(tmp_db))
    database.init_db()
    day = "2026-10-01"
    # 1. a leftover misattribution: a browser credited with a file write
    database.add_activity(day, "Firefox", "Docs", "Browser", "Alpha",
                          1000, 1060, 0, path=r"D:\Work\Alpha\notes.md",
                          source="path")
    # 2. a cache path recorded as work
    database.add_activity(day, "Visual Studio Code", "main.py", "Coding",
                          "Alpha", 2000, 2100, 0,
                          path=r"D:\Work\Alpha\database\http_cache\abc.json",
                          source="path")
    # 3. ordinary browser time, no file credit
    database.add_activity(day, "Firefox", "Paper", "Research", None,
                          3000, 3300, 0)
    database.add_activity(day, "Firefox", "Video", "Leisure", None,
                          4000, 4120, 0)
    database.add_activity(day, "Firefox", "Tab", "Browser", None,
                          5000, 5030, 0)
    return str(tmp_db)


def test_check_reports_exactly_the_seeded_rows(tmp_path, monkeypatch):
    db = _seed(tmp_path, monkeypatch)
    result = attribution_check.check(db, since="1999-01-01")

    assert result["non_authoring_credits"] == [
        ("Firefox", "Browser", "Alpha", 60)]
    assert result["noise_paths"] == [
        r"D:\Work\Alpha\database\http_cache\abc.json"]
    assert result["browser_split"] == {
        "Research": 300, "Leisure": 120, "Browser": 90}


def test_check_respects_since(tmp_path, monkeypatch):
    db = _seed(tmp_path, monkeypatch)
    result = attribution_check.check(db, since="2026-10-02")
    assert result == {"non_authoring_credits": [], "noise_paths": [],
                      "browser_split": {},
                      "authoring": {"by_app": {}, "coding_paths": []},
                      "research_split": {}}


def test_log_named_and_cache_dir_paths_are_noise(tmp_path, monkeypatch):
    tmp_db = tmp_path / "activity.db"
    monkeypatch.setattr(database, "DB_PATH", str(tmp_db))
    database.init_db()
    for i, p in enumerate([r"C:\P\eod_log.txt", r"C:\P\Cache\x.bin",
                           r"C:\P\CHANGELOG.md", r"C:\P\src\main.py"]):
        database.add_activity("2026-10-01", "Visual Studio Code", "t",
                              "Coding", "P", 100 * i, 100 * i + 10, 0,
                              path=p, source="path")
    result = attribution_check.check(str(tmp_db), since="1999-01-01")
    assert sorted(result["noise_paths"]) == [r"C:\P\Cache\x.bin",
                                             r"C:\P\eod_log.txt"]


def test_the_watchers_ignored_segments_are_noise(tmp_path, monkeypatch):
    tmp_db = tmp_path / "activity.db"
    monkeypatch.setattr(database, "DB_PATH", str(tmp_db))
    database.init_db()
    for i, p in enumerate([r"C:\P\tmp\a.json", r"C:\P\Temp\b.json",
                           r"C:\P\node_modules\c.js", r"C:\P\src\d.py"]):
        database.add_activity("2026-10-01", "Visual Studio Code", "t",
                              "Coding", "P", 100 * i, 100 * i + 10, 0,
                              path=p, source="path")
    result = attribution_check.check(str(tmp_db), since="1999-01-01")
    assert sorted(result["noise_paths"]) == [
        r"C:\P\Temp\b.json", r"C:\P\node_modules\c.js", r"C:\P\tmp\a.json"]


def _seed_sources(tmp_path, monkeypatch):
    tmp_db = tmp_path / "activity.db"
    monkeypatch.setattr(database, "DB_PATH", str(tmp_db))
    database.init_db()
    day = "2026-10-01"
    rows = [
        # app, category, path, source, seconds, idle
        ("Blender", "3D / Modeling", r"D:\B\Car\car.blend", "path", 300, 0),
        ("Blender", "3D / Modeling", r"D:\B\Car\car.blend", "carry", 600, 0),
        ("Blender", "3D / Modeling", None, "title", 120, 0),
        ("Blender", "3D / Modeling", None, None, 60, 0),
        ("VS Code", "Coding", r"D:\S\App\main.py", "path", 200, 0),
        ("VS Code", "Coding", r"D:\S\App\util.py", "path", 100, 0),
        ("VS Code", "Coding", r"D:\S\App\main.py", "carry", 50, 0),
        ("Terminal", "Coding", None, "title", 30, 0),
        ("Idle", "Coding", None, None, 999, 1),          # idle never counts
        ("Firefox", "Browser", None, "title", 500, 0),   # not file-creating
        ("Firefox", "Research", None, "research", 240, 0),
        ("Firefox", "Research", None, "research", 60, 0),
        ("Firefox", "Research", None, "learning", 180, 0),
    ]
    t = 10_000
    for app, cat, path, source, secs, idle in rows:
        database.add_activity(day, app, "t", cat, None, t, t + secs, idle,
                              path=path, source=source)
        t += secs + 1
    return str(tmp_db)


def test_authoring_reports_each_file_creating_app_by_source(tmp_path, monkeypatch):
    db = _seed_sources(tmp_path, monkeypatch)
    result = attribution_check.check(db, since="1999-01-01")
    assert result["authoring"]["by_app"] == {
        "Blender": {"path": 300, "carry": 600, "title": 120, "none": 60},
        "VS Code": {"path": 300, "carry": 50, "title": 0, "none": 0},
        "Terminal": {"path": 0, "carry": 0, "title": 30, "none": 0},
    }
    assert result["authoring"]["coding_paths"] == [
        r"D:\S\App\main.py", r"D:\S\App\util.py"]


def test_research_split_separates_linked_research_from_learning(tmp_path, monkeypatch):
    db = _seed_sources(tmp_path, monkeypatch)
    result = attribution_check.check(db, since="1999-01-01")
    assert result["research_split"] == {"research": 300, "learning": 180}


def test_the_report_prints_the_new_sections(tmp_path, monkeypatch):
    db = _seed_sources(tmp_path, monkeypatch)
    text = attribution_check.format_report(
        attribution_check.check(db, since="1999-01-01"), "1999-01-01")
    assert "4. File-creating apps by attribution source" in text
    assert "Blender: path 5.0 min, carry 10.0 min, title 2.0 min, none 1.0 min" in text
    assert r"D:\S\App\util.py" in text
    assert "5. Research time: linked to a project vs learning" in text
    assert "research: 5.0 min" in text and "learning: 3.0 min" in text


def test_check_never_writes(tmp_path, monkeypatch):
    db = _seed(tmp_path, monkeypatch)
    import os
    before = os.stat(db).st_mtime_ns
    attribution_check.check(db, since="1999-01-01")
    assert os.stat(db).st_mtime_ns == before
