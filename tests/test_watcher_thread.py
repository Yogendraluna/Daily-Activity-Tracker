import os
import time

import pytest

import watcher


@pytest.fixture
def root(tmp_path):
    """A real project root on disk: <root>\\<Project>\\<file>."""
    (tmp_path / "DemoProject" / "Blender").mkdir(parents=True)
    return str(tmp_path)


def _settle(w, predicate, timeout=5.0):
    """ReadDirectoryChangesW is asynchronous; poll instead of sleeping blindly."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_records_a_write_inside_a_root(root):
    w = watcher.Watcher([root])
    w.start()
    try:
        t0 = time.time()
        target = os.path.join(root, "DemoProject", "Blender", "car.blend")
        with open(target, "w") as f:
            f.write("x")
        assert _settle(w, lambda: w.latest_between(t0, time.time()) is not None)
        assert w.latest_between(t0, time.time()).endswith("car.blend")
    finally:
        w.stop()


def test_ignores_a_generated_file(root):
    w = watcher.Watcher([root])
    w.start()
    try:
        t0 = time.time()
        os.makedirs(os.path.join(root, "DemoProject", "__pycache__"))
        with open(os.path.join(root, "DemoProject", "__pycache__", "x.pyc"), "w") as f:
            f.write("x")
        time.sleep(1.0)                      # give the event time to arrive
        assert w.latest_between(t0, time.time()) is None
    finally:
        w.stop()


def test_latest_between_respects_the_window(root):
    w = watcher.Watcher([root])
    w.start()
    try:
        with open(os.path.join(root, "DemoProject", "Blender", "a.blend"), "w") as f:
            f.write("x")
        assert _settle(w, lambda: w.latest_between(0, time.time()) is not None)
        # A window that closed before the write must not see it.
        assert w.latest_between(0, 1.0) is None
    finally:
        w.stop()


def test_stop_is_idempotent_and_joins(root):
    w = watcher.Watcher([root])
    w.start()
    threads = list(w._threads)          # stop() empties the list; hold a ref
    assert threads and all(t.is_alive() for t in threads)
    w.stop()
    w.stop()                            # a second call must not raise
    assert not any(t.is_alive() for t in threads)


# -- Review Focus 3: an unusable root must be skipped, never fatal ----------
def test_a_missing_root_is_skipped_not_fatal(root):
    w = watcher.Watcher([root, r"Z:\NoSuchDriveHopefully"])
    w.start()
    try:
        assert w.roots == [root]
    finally:
        w.stop()


# -- Review Focus 5: an overflowed buffer must not kill the thread ---------
def test_an_overflowed_empty_batch_does_not_kill_the_thread(root, monkeypatch):
    """A 64KB buffer overflow returns an empty result set and drops events.
    The thread has to keep watching rather than fall out of its loop."""
    calls = {"n": 0}

    def fake_read(handle, size, recursive, flags, overlapped, completion):
        calls["n"] += 1
        if calls["n"] == 1:
            return []                       # overflowed: events were dropped
        if calls["n"] == 2:
            return [(1, os.path.join("DemoProject", "Blender", "late.blend"))]
        time.sleep(0.05)                    # idle, so the thread stays alive
        return []

    monkeypatch.setattr(watcher.win32file, "ReadDirectoryChangesW", fake_read)
    w = watcher.Watcher([root])
    w.start()
    try:
        assert _settle(w, lambda: w.latest_between(0, time.time()) is not None)
        assert w.latest_between(0, time.time()).endswith("late.blend")
        assert calls["n"] >= 2               # it kept going past the empty batch
    finally:
        w.stop()


def test_no_usable_roots_still_starts_and_returns_nothing():
    w = watcher.Watcher([r"Z:\NoSuchDriveHopefully"])
    w.start()
    try:
        assert w.roots == []
        assert w.latest_between(0, time.time()) is None
    finally:
        w.stop()


# -- The app's own output lives inside a watched root ----------------------
@pytest.fixture
def data_dir(root, monkeypatch):
    """Point config.DATA_DIR at <root>/data, as the real one sits inside a watched root."""
    import config
    d = os.path.join(root, "data")
    os.makedirs(os.path.join(d, "reports"))
    monkeypatch.setattr(config, "DATA_DIR", d)
    return d


def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("x")
    return path


def test_a_write_inside_the_data_dir_is_never_recorded(root, data_dir):
    w = watcher.Watcher([root])
    w._record(_touch(os.path.join(data_dir, "reports", "2026-10-11.md")))
    w._record(_touch(os.path.join(data_dir, "backups", "notes.md")))
    assert w.latest_between(0, time.time() + 1) is None


def test_data_dir_comparison_ignores_case_and_slash_style(root, data_dir):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(data_dir, "reports", "r.md"))
    w._record(p.upper().replace("\\", "/"))
    assert w.latest_between(0, time.time() + 1) is None


def test_a_write_under_never_watch_is_never_recorded(root, tmp_path, monkeypatch):
    import config
    banned = tmp_path / "Banned"
    monkeypatch.setattr(config, "NEVER_WATCH", [str(banned)])
    w = watcher.Watcher([root])
    w._record(_touch(str(banned / "Game" / "notes.md")))
    assert w.latest_between(0, time.time() + 1) is None


def test_a_sibling_with_the_same_prefix_is_still_recorded(root, data_dir):
    """The separator boundary: 'datafiles' is not inside 'data'."""
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "datafiles", "x.md"))
    w._record(p)
    assert w.latest_between(0, time.time() + 1) == p


# -- Directory events must not be recorded ----------------------------------
def test_a_directory_event_is_not_recorded_but_a_file_is(root):
    """is_interesting only checks parent segments, so the event on the
    directory .../Saved itself would otherwise pass."""
    w = watcher.Watcher([root])
    saved = os.path.join(root, "DemoProject", "Saved")
    os.makedirs(saved)
    assert watcher.is_interesting(saved)         # the filter alone lets it through
    w._record(saved)
    assert w.latest_between(0, time.time() + 1) is None

    f = _touch(os.path.join(root, "DemoProject", "Blender", "ok.blend"))
    w._record(f)
    assert w.latest_between(0, time.time() + 1) == f


def test_a_real_directory_creation_is_not_recorded_end_to_end(root):
    w = watcher.Watcher([root])
    w.start()
    try:
        t0 = time.time()
        os.makedirs(os.path.join(root, "DemoProject", "Saved"))
        time.sleep(1.0)
        assert w.latest_between(t0, time.time()) is None
    finally:
        w.stop()


def test_module_level_latest_between_never_raises(monkeypatch):
    class Boom:
        def latest_between(self, a, b):
            raise RuntimeError("boom")
    monkeypatch.setattr(watcher, "INSTANCE", Boom())
    assert watcher.latest_between(0, 1) is None
    monkeypatch.setattr(watcher, "INSTANCE", None)
    assert watcher.latest_between(0, 1) is None
