import pytest

import classifier


def test_known_game_exe_is_leisure():
    app, cat, _ = classifier.classify("cs2.exe", "Counter-Strike 2")
    assert cat == "Leisure"
    assert app == "Counter-Strike 2"


def test_unknown_exe_in_a_steam_library_is_leisure():
    """The exe is in neither APP_MAP nor LEISURE_EXES, so only the install
    location can classify it — which is the whole point of the detection."""
    _, cat, _ = classifier.classify(
        "neverheardofit.exe", "Some Game",
        exe_path=r"D:\SteamLibrary\steamapps\common\SomeGame\neverheardofit.exe")
    assert cat == "Leisure"


def test_unknown_exe_in_an_epic_games_folder_is_leisure():
    _, cat, _ = classifier.classify(
        "alsounknown.exe", "Some Game",
        exe_path=r"C:\Program Files\Epic Games\SomeGame\alsounknown.exe")
    assert cat == "Leisure"


def test_an_unknown_exe_outside_any_game_library_is_not_leisure():
    _, cat, _ = classifier.classify(
        "neverheardofit.exe", "Some Tool",
        exe_path=r"D:\Script\mytool\neverheardofit.exe")
    assert cat == "Other"


def test_a_real_tool_in_program_files_is_not_leisure():
    _, cat, _ = classifier.classify(
        "blender.exe", "Blender",
        exe_path=r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe")
    assert cat == "3D / Modeling"


def test_a_mapped_app_is_never_reclassified_by_its_location():
    # Steam-installed Blender is still Blender.
    _, cat, _ = classifier.classify(
        "blender.exe", "Blender",
        exe_path=r"D:\SteamLibrary\steamapps\common\Blender\blender.exe")
    assert cat == "3D / Modeling"


def test_user_override_list_wins_over_detection():
    classifier.LEISURE_EXES.add("myweirdgame.exe")
    try:
        _, cat, _ = classifier.classify("myweirdgame.exe", "x")
        assert cat == "Leisure"
    finally:
        classifier.LEISURE_EXES.discard("myweirdgame.exe")


def test_missing_exe_path_does_not_crash():
    _, cat, _ = classifier.classify("unknown.exe", "Something", exe_path=None)
    assert cat == "Other"


def test_leisure_is_excluded_from_work():
    import summarizer
    assert "Leisure" in summarizer.NON_WORK_CATEGORIES


def test_a_folder_merely_named_games_is_not_a_game_library():
    """A project folder called Games under a declared root is authored work.
    Classifying it as Leisure would silently erase it from the report, which
    is why the bare "\\games\\" marker was removed."""
    _, cat, _ = classifier.classify(
        "mytool.exe", "My Tool",
        exe_path=r"D:\Script\Games\mytool.exe")
    assert cat == "Other"


def test_the_specific_store_markers_still_match():
    for path in (r"D:\SteamLibrary\steamapps\common\G\g.exe",
                 r"C:\Program Files\Epic Games\G\g.exe",
                 r"C:\Riot Games\G\g.exe",
                 r"C:\Program Files\EA Games\G\g.exe",
                 r"C:\Ubisoft\G\g.exe"):
        _, cat, _ = classifier.classify("unmapped.exe", "G", exe_path=path)
        assert cat == "Leisure", path


def test_a_game_is_absent_from_work_done_but_present_in_the_breakdown():
    import summarizer
    agg = {
        "total": 5400.0,
        "by_proj": {("Counter-Strike 2", "General", "Leisure", False): 3600.0,
                    ("Blender", "Beetle Car", "3D / Modeling", True): 1800.0},
        "proj_count": {("Counter-Strike 2", "General", "Leisure", False): 3,
                       ("Blender", "Beetle Car", "3D / Modeling", True): 5},
        "by_cat": {"Leisure": 3600.0, "3D / Modeling": 1800.0},
    }
    tasks, notes = summarizer._rule_based_tasks("1999-01-01", agg, [])
    text = " ".join(t["text"] for t in tasks)
    assert "Counter-Strike 2" not in text
    assert "Beetle Car" in text
    # The category breakdown still counts the game's time.
    assert agg["by_cat"]["Leisure"] == 3600.0
    assert "Leisure" in notes


def _game_folders():
    import database
    import settings
    database.init_db()
    settings.set("extra_game_folders", ["D:\\Games", "D:\\GOG"])


def test_a_path_under_the_anchored_game_library_is_leisure():
    _game_folders()
    for path in (r"D:\Games\X\launcher.exe", r"d:/gog/Witcher/witcher.exe"):
        _, cat, _ = classifier.classify("unmapped.exe", "G", exe_path=path)
        assert cat == "Leisure", path


def test_the_anchored_prefix_does_not_reach_a_nested_games_folder():
    _game_folders()
    for path in (r"D:\Script\Games\mytool.exe", r"E:\Games\mytool.exe",
                 r"D:\GamesWorkshop\mytool.exe", r"D:\EpicGame\UE_5.4\ue.exe"):
        _, cat, _ = classifier.classify("unmapped.exe", "T", exe_path=path)
        assert cat == "Other", path


@pytest.mark.parametrize("exe,app,cat", [
    ("adobe premiere pro.exe", "Premiere Pro", "Video / Editing"),
    ("pureref.exe", "PureRef", "2D / Design"),
    ("realityscan.exe", "RealityScan", "3D / Photogrammetry"),
    ("appletv.exe", "Apple TV", "Leisure"),
    ("meldstudio.exe", "Meld Studio", "Recording"),
    ("lockapp.exe", "Lock screen", "System"),
    ("affinity.exe", "Affinity", "2D / Design"),
    ("notepad.exe", "Notepad", "Documents"),
    ("notepad++.exe", "Notepad++", "Coding"),
    ("partyanimals.exe", "Party Animals", "Leisure"),
    ("vlc.exe", "VLC", "Leisure"),
])
def test_real_executables_seen_on_this_machine_are_mapped(exe, app, cat):
    a, c, _ = classifier.classify(exe, "x")
    assert (a, c) == (app, cat)


def test_authoring_categories_exclude_every_non_creating_category():
    for cat in ("Browser", "AI Assistant", "Communication", "Music", "System",
                "Leisure", "Recording", "Research", "YouTube Channel", "Other"):
        assert cat not in classifier.AUTHORING_CATEGORIES
