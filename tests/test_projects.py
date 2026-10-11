import projects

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
    assert projects.active_roots([r"D:\EpicGame", r"D:\Games"]) == []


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
