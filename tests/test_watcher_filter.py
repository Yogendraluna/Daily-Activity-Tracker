import watcher


def test_a_saved_blend_file_is_interesting():
    assert watcher.is_interesting(r"D:\BlenderProjects\Beetle Car\Blender\car.blend")


def test_a_source_file_is_interesting():
    assert watcher.is_interesting(r"D:\Script\Expo-Tracker\app\main.py")


def test_a_texture_is_interesting():
    assert watcher.is_interesting(r"D:\BlenderProjects\Beetle Car\Texture\body.png")


def test_unreal_saved_is_ignored():
    assert not watcher.is_interesting(
        r"D:\Script\MyGame\Saved\Autosaves\Map_Auto1.umap")


def test_unreal_intermediate_and_ddc_are_ignored():
    assert not watcher.is_interesting(
        r"D:\Script\MyGame\Intermediate\Build\x.obj")
    assert not watcher.is_interesting(
        r"D:\Script\MyGame\DerivedDataCache\a\b.udd")


def test_git_internals_are_ignored():
    assert not watcher.is_interesting(r"D:\Script\Expo-Tracker\.git\index")


def test_python_and_node_caches_are_ignored():
    assert not watcher.is_interesting(
        r"D:\Script\Expo-Tracker\__pycache__\main.cpython-311.pyc")
    assert not watcher.is_interesting(
        r"D:\Script\Expo-Tracker\node_modules\left-pad\index.js")


def test_blender_backup_files_are_ignored():
    assert not watcher.is_interesting(r"D:\BlenderProjects\Beetle Car\Blender\car.blend1")


def test_temp_lock_and_office_files_are_ignored():
    assert not watcher.is_interesting(r"D:\Script\a\b\thing.tmp")
    assert not watcher.is_interesting(r"D:\Script\a\b\thing.lock")
    assert not watcher.is_interesting(r"D:\Script\a\b\~$report.docx")


def test_segment_match_is_whole_segment_only():
    # A project legitimately called "Saved Game" must not be filtered out.
    assert watcher.is_interesting(r"D:\Script\Saved Game\src\main.py")


def test_case_does_not_matter():
    assert not watcher.is_interesting(r"D:\Script\MyGame\SAVED\x.umap")


def test_empty_path_is_not_interesting():
    assert not watcher.is_interesting("")
    assert not watcher.is_interesting(None)


def test_the_trackers_own_database_is_ignored():
    # config.DATA_DIR lives inside the D:\Script root, and the app writes these
    # continuously — without this the watcher would feed on its own output.
    base = r"D:\Script\Daily-Activity-Tracker\data\activity"
    for ext in (".db", ".db-wal", ".db-shm", ".db-journal"):
        assert not watcher.is_interesting(base + ext)


def test_other_sqlite_files_are_ignored():
    assert not watcher.is_interesting(r"D:\Script\thing\store.sqlite")
    assert not watcher.is_interesting(r"D:\Script\thing\store.sqlite3")


def test_tooling_caches_are_ignored():
    for seg in (".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
                ".superpowers", "site-packages", ".expo"):
        assert not watcher.is_interesting(
            "D:\\Script\\Proj\\" + seg + "\\inner\\x.py")


def test_a_unity_style_library_folder_is_still_interesting():
    # Deliberately NOT filtered: "Library" is a plausible authored
    # folder name and a false drop costs more than the noise they catch.
    assert watcher.is_interesting(r"D:\BlenderProjects\Beetle Car\Library\ref.png")


def test_no_configured_root_is_itself_filtered():
    """Guard: if a declared root contained an ignored segment, every file
    beneath it would be silently dropped and the feature would do nothing."""
    import os
    import config
    for root in config.PROJECT_ROOTS:
        for seg in root.split(os.sep):
            assert seg.lower() not in watcher.IGNORED_SEGMENTS, root


def test_an_obj_asset_folder_is_interesting():
    """In a 3D root "obj" is a file format, not a build directory."""
    assert watcher.is_interesting(r"D:\BlenderProjects\Kailash_3D\obj\Kailash_3D_Face.obj")
    assert watcher.is_interesting(r"D:\BlenderProjects\Kailash_3D\obj\face_diffuse.png")


def test_http_cache_and_cache_folders_are_ignored():
    assert not watcher.is_interesting(
        r"D:\Script\Expo-Tracker\database\http_cache\28\2842d45f.json")
    assert not watcher.is_interesting(r"D:\Script\QuantLab\data\cache\x.parquet")
    assert not watcher.is_interesting(r"D:\Script\Proj\caches\a.bin")
    assert not watcher.is_interesting(r"D:\Script\Proj\tmp\a.txt")
    assert not watcher.is_interesting(r"D:\Script\Proj\temp\a.txt")


def test_log_named_files_are_ignored_whatever_their_extension():
    assert not watcher.is_interesting(r"D:\Script\QuantLab\data\paper\eod_log.txt")
    assert not watcher.is_interesting(r"D:\Script\Proj\server-log.json")
    assert not watcher.is_interesting(r"D:\Script\Proj\run.log.txt")
    assert not watcher.is_interesting(r"D:\Script\Proj\LOG.txt")


def test_words_merely_ending_in_log_are_still_interesting():
    assert watcher.is_interesting(r"D:\Script\Proj\CHANGELOG.md")
    assert watcher.is_interesting(r"D:\Script\Proj\blog.md")
    assert watcher.is_interesting(r"D:\Script\Proj\catalog.json")


def test_is_log_name_takes_a_file_name():
    assert watcher._is_log_name("eod_log.txt")
    assert watcher._is_log_name("LOG.txt")
    assert watcher._is_log_name("run.log.txt")
    assert not watcher._is_log_name("CHANGELOG.md")
    assert not watcher._is_log_name("notes.txt")


def test_atomic_write_temp_names_are_ignored():
    assert not watcher.is_interesting(
        r"D:\Script\Proj\docs\design.md.tmp.30928.d174bc00854c")
    assert not watcher.is_interesting(r"D:\Script\Proj\src\main.py.TMP.1.ab")


def test_sed_temp_names_are_ignored():
    assert not watcher.is_interesting(r"D:\Script\Proj\src\sedAb12Cd")
    assert not watcher.is_interesting(r"D:\Script\Proj\sed0x9KzQ")


def test_names_that_only_resemble_temp_names_are_kept():
    for name in ("sed.py", "sedAb12C", "sedAb12Cde", "sedAb12Cd.txt",
                 "notes.tmpl.md", "template.md"):
        assert watcher.is_interesting("D:\\Script\\Proj\\" + name), name
