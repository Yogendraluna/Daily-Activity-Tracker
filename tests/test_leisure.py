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
