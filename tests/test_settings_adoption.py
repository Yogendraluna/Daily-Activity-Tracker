"""An install from before the Settings screen keeps behaving as it did."""
import os
import subprocess
import sys
from pathlib import Path

import database
import settings

REPO = Path(settings.__file__).resolve().parent
TOOL = REPO / "tools" / "import_settings.py"


def _with_activity():
    database.init_db()
    database.add_activity("2026-12-01", "Blender", "a", "3D / Modeling", "P", 0, 60, 0)


def _import(*args):
    r = subprocess.run([sys.executable, str(TOOL), "--db", str(database.DB_PATH), *args],
                       capture_output=True, text=True, cwd=str(REPO), env=dict(os.environ))
    assert r.returncode == 0, r.stderr
    settings.reset_cache()
    return r.stdout


def test_new_install_is_not_adopted():
    database.init_db()
    assert settings.adopt_existing_install("2026-12-28") is False
    assert settings.get("setup_done") is False
    assert settings.get("ai_enabled") is False


def test_existing_install_keeps_old_hours_and_ai():
    _with_activity()
    assert settings.adopt_existing_install("2026-12-28") is True
    assert settings.get("setup_done") is True
    assert settings.get("track_from") == "10:00"
    assert settings.get("report_time") == "18:30"
    assert settings.get("ai_enabled") is True
    assert settings.get("ai_enabled_since") == "2026-12-28"


def test_adoption_runs_once():
    _with_activity()
    settings.adopt_existing_install("2026-12-28")
    settings.set("track_from", "07:00")
    assert settings.adopt_existing_install("2026-12-29") is False
    assert settings.get("track_from") == "07:00"


def test_import_then_adopt_keeps_imported_values():
    _with_activity()
    _import("--root", r"D:\Work", "--root", r"D:\Code", "--ignore", r"D:\Engine",
            "--game-folder", r"D:\Play", "--track-from", "08:00",
            "--report-time", "17:00", "--ai")
    assert settings.adopt_existing_install("2026-12-28") is False
    assert settings.get("setup_done") is True
    assert settings.get("project_roots") == [
        {"path": r"D:\Work", "kind": "children"}, {"path": r"D:\Code", "kind": "children"}]
    assert settings.get("ignored_folders") == [r"D:\Engine"]
    assert settings.get("extra_game_folders") == [r"D:\Play"]
    assert (settings.get("track_from"), settings.get("report_time")) == ("08:00", "17:00")
    assert settings.get("ai_enabled") is True


def test_import_does_not_overwrite_saved_values():
    _with_activity()
    settings.set("track_from", "06:00")
    out = _import("--track-from", "08:00", "--report-time", "17:00")
    assert settings.get("track_from") == "06:00"
    assert settings.get("report_time") == "17:00"
    assert "track_from" in out and "kept" in out
    assert settings.get("ai_enabled") is False


def test_import_refuses_a_missing_database(tmp_path):
    missing = tmp_path / "nope.db"
    r = subprocess.run([sys.executable, str(TOOL), "--db", str(missing),
                        "--track-from", "08:00", "--report-time", "17:00"],
                       capture_output=True, text=True, cwd=str(REPO))
    assert r.returncode != 0 and not missing.exists()


def test_a_new_install_keeps_its_defaults_on_the_second_launch():
    database.init_db()
    settings.adopt_existing_install("2026-12-27")            # first launch
    _with_activity()                                         # a day of use
    assert settings.adopt_existing_install("2026-12-28") is False
    assert settings.get("track_from") == "09:00"
    assert settings.get("ai_enabled") is False
    assert settings.get("setup_done") is False
