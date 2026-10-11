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
