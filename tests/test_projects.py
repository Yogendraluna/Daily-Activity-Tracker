import os

import pytest

import database
import projects
import settings

ROOTS = [r"D:\BlenderProjects", r"D:\Script"]


def test_resolves_project_from_second_level():
    r = projects.resolve(r"D:\BlenderProjects\Beetle Car\Blender\car.blend", ROOTS)
    assert r is not None
    assert r.project == "Beetle Car"
    assert r.root == r"D:\BlenderProjects"


def test_keeps_original_casing_and_spaces():
    r = projects.resolve(r"D:\BlenderProjects\Ferrari_SF90_Stradale\Blender\a.blend", ROOTS)
    assert r.project == "Ferrari_SF90_Stradale"


def test_matches_regardless_of_case_or_slash_direction():
    r = projects.resolve("d:/script/Expo-Tracker/app/main.py", ROOTS)
    assert r.project == "Expo-Tracker"


def test_deep_nesting_still_reports_level_two():
    r = projects.resolve(r"D:\Script\Expo-Tracker\app\api\v1\routes.py", ROOTS)
    assert r.project == "Expo-Tracker"


# -- Review Focus 1: a file directly in a root has no project folder --------
def test_file_sitting_directly_in_a_root_is_not_a_project():
    assert projects.resolve(r"D:\Script\README.md", ROOTS) is None


def test_the_root_itself_is_not_a_project():
    assert projects.resolve(r"D:\Script", ROOTS) is None


# -- Review Focus 2: nested roots, longest match wins -----------------------
def test_longest_matching_root_wins():
    nested = [r"D:\Script", r"D:\Script\Sandbox"]
    r = projects.resolve(r"D:\Script\Sandbox\Toy\main.py", nested)
    assert r.project == "Toy"
    assert r.root == r"D:\Script\Sandbox"


def test_path_outside_every_root_is_none():
    assert projects.resolve(r"C:\Users\lunay\Downloads\thing.png", ROOTS) is None


def test_empty_and_none_paths_are_none():
    assert projects.resolve("", ROOTS) is None
    assert projects.resolve(None, ROOTS) is None


# -- never-watch set --------------------------------------------------------
def test_never_watched_roots_are_dropped_even_if_declared():
    import tempfile
    base = tempfile.mkdtemp()
    os.makedirs(os.path.join(base, "Engine", "Sub"))
    database.init_db()
    settings.set("ignored_folders", [os.path.join(base, "Engine")])
    assert projects.active_roots([os.path.join(base, "Engine"),
                                  os.path.join(base, "Engine", "Sub"), base]) == [base]


def test_a_prefix_that_is_not_a_path_boundary_does_not_match():
    # D:\Scripts is a different folder from D:\Script
    assert projects.resolve(r"D:\Scripts\Other\x.py", [r"D:\Script"]) is None


def test_a_relative_path_is_never_resolved():
    # Otherwise abspath() anchors it to the tracker's own cwd and the file is
    # attributed to whatever project that happens to sit in.
    assert projects.resolve("tracker.py", ROOTS) is None
    assert projects.resolve(r"Script\Expo-Tracker\app\main.py", ROOTS) is None


def test_a_drive_relative_path_is_never_resolved():
    assert projects.resolve("D:tracker.py", ROOTS) is None


def test_dot_dot_segments_are_still_normalised():
    r = projects.resolve(r"D:\Script\Expo-Tracker\..\Other\x.py", ROOTS)
    assert r is not None and r.project == "Other"


def test_doubled_separators_are_still_normalised():
    r = projects.resolve("D:\\Script\\\\Expo-Tracker\\app.py", ROOTS)
    assert r is not None and r.project == "Expo-Tracker"


def test_a_trailing_separator_on_a_project_folder_is_not_a_project():
    assert projects.resolve("D:\\Script\\Expo-Tracker\\", ROOTS) is None


def test_active_roots_skips_a_root_that_does_not_exist():
    assert projects.active_roots([r"Z:\NoSuchDriveHopefully"]) == []


# -- folder types -------------------------------------------------------------
def test_single_root_is_the_project():
    roots = [{"path": r"D:\Thesis", "kind": "single"}]
    assert projects.resolve(r"D:\Thesis\ch1.docx", roots).project == "Thesis"
    assert projects.resolve(r"D:\Thesis\figs\a.png", roots).project == "Thesis"
    assert projects.resolve(r"d:/thesis/figs/a.png", roots).project == "Thesis"
    assert projects.resolve(r"D:\Thesis", roots) is None


def test_longest_root_wins_across_kinds():
    roots = [{"path": r"D:\Work", "kind": "children"},
             {"path": r"D:\Work\Acme\Site", "kind": "single"}]
    assert projects.resolve(r"D:\Work\Acme\Site\a.psd", roots).project == "Site"
    assert projects.resolve(r"D:\Work\Acme\b.psd", roots).project == "Acme"


def test_resolve_uses_the_saved_folders():
    database.init_db()
    assert projects.resolve(r"D:\Thesis\ch1.docx") is None
    settings.set("project_roots", [{"path": r"D:\Thesis", "kind": "single"}])
    assert projects.resolve(r"D:\Thesis\ch1.docx").project == "Thesis"


# -- which folders may be added -----------------------------------------------
@pytest.fixture
def outside_appdata(monkeypatch):
    """tmp_path sits inside AppData, which is refused; lift just that rule."""
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.delenv("APPDATA")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\nobody")


def _refused():
    e = os.environ
    out = ["C:\\", "relative\\path", "D:relative", "", r"Z:\NoSuchFolderHere",
           e["USERPROFILE"], os.path.dirname(e["USERPROFILE"])]
    for name in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "APPDATA", "LOCALAPPDATA"):
        out.append(e[name])
    out += [os.path.join(e["USERPROFILE"], "AppData"),
            os.path.join(e["USERPROFILE"], "AppData", "LocalLow"), e["ProgramData"],
            os.path.join(e["WINDIR"], "System32"),
            os.path.join(e["ProgramFiles"], "Common Files"),
            os.path.join(e["LOCALAPPDATA"], "Temp")]
    return out


@pytest.mark.parametrize("path", _refused())
def test_refused_roots(path):
    with pytest.raises(settings.SettingError):
        projects.validate_root(path)


def test_a_file_is_not_a_folder(tmp_path, outside_appdata):
    f = tmp_path / "a.txt"
    f.write_text("x")
    with pytest.raises(settings.SettingError):
        projects.validate_root(str(f))


def test_documents_subfolder_is_allowed(tmp_path, monkeypatch, outside_appdata):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    d = tmp_path / "Documents" / "Work"
    d.mkdir(parents=True)
    assert projects.validate_root(str(d) + "\\") == str(d)
    with pytest.raises(settings.SettingError):
        projects.validate_root(str(tmp_path))


def test_missing_saved_root_is_kept_and_reported(tmp_path):
    database.init_db()
    gone, here = tmp_path / "Gone", tmp_path / "Here"
    for name in ("Beta", "Alpha", ".git", "__pycache__"):
        (here / name).mkdir(parents=True)
    settings.set("project_roots", [{"path": str(gone), "kind": "children"},
                                   {"path": str(here), "kind": "children"}])
    assert projects.describe_roots() == [
        {"path": str(gone), "kind": "children", "missing": True, "projects": []},
        {"path": str(here), "kind": "children", "missing": False,
         "projects": ["Alpha", "Beta"]}]
    assert projects.active_roots() == [str(here)]


def test_described_projects_are_capped(tmp_path):
    database.init_db()
    for i in range(20):
        (tmp_path / "w" / f"P{i:02}").mkdir(parents=True)
    settings.set("project_roots", [{"path": str(tmp_path / "w"), "kind": "children"}])
    assert len(projects.describe_roots()[0]["projects"]) == 12
