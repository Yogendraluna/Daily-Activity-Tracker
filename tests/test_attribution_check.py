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
                      "browser_split": {}}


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


def test_check_never_writes(tmp_path, monkeypatch):
    db = _seed(tmp_path, monkeypatch)
    import os
    before = os.stat(db).st_mtime_ns
    attribution_check.check(db, since="1999-01-01")
    assert os.stat(db).st_mtime_ns == before
