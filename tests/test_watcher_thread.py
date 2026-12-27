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
        t0 = time.time() - 0.1     # mtime can lag the clock (coarse ~16ms NTFS timer tick)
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
        t0 = time.time() - 0.1     # mtime can lag the clock (coarse ~16ms NTFS timer tick)
        os.makedirs(os.path.join(root, "DemoProject", "__pycache__"))
        with open(os.path.join(root, "DemoProject", "__pycache__", "x.pyc"), "w") as f:
            f.write("x")
        time.sleep(1.0)                      # give the event time to arrive
        assert w.latest_between(t0, time.time()) is None
        # Positive control: prove the thread is alive and still recording, so
        # the assertion above cannot pass merely because the watcher died.
        ok = os.path.join(root, "DemoProject", "real.txt")
        with open(ok, "w") as f:
            f.write("x")
        assert _settle(w, lambda: w.latest_between(t0, time.time()) is not None)
        assert w.latest_between(t0, time.time()) == ok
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

    # _record only accepts paths that exist as files, so the faked event needs one.
    with open(os.path.join(root, "DemoProject", "Blender", "late.blend"), "w") as f:
        f.write("x")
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


def test_a_write_in_an_ignored_folder_is_never_recorded(root, tmp_path):
    import database
    import settings
    banned = tmp_path / "Banned"
    database.init_db()
    settings.set("ignored_folders", [str(banned)])
    w = watcher.Watcher([root])
    w._record(_touch(str(banned / "Game" / "notes.md")))
    assert w.latest_between(0, time.time() + 1) is None


def test_a_sibling_with_the_same_prefix_is_still_recorded(root, data_dir):
    """The separator boundary: 'datafiles' is not inside 'data'."""
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "datafiles", "x.md"))
    w._record(p)
    assert w.latest_between(0, time.time() + 1) == p


def test_folders_above_the_root_never_veto_a_write(tmp_path):
    """The root itself sits under a folder called 'temp' (as pytest's tmp_path
    does under AppData/Local/Temp); only segments below the root count."""
    r = tmp_path / "temp" / "root"
    (r / "Proj").mkdir(parents=True)
    w = watcher.Watcher([str(r)])
    p = _touch(str(r / "Proj" / "notes.md"))
    w._record(p)
    assert w.latest_between(0, time.time() + 1) == p
    # ...while a cache folder *below* the root is still filtered.
    w2 = watcher.Watcher([str(r)])
    w2._record(_touch(str(r / "Proj" / "cache" / "x.md")))
    assert w2.latest_between(0, time.time() + 1) is None


# -- Directory events must not be recorded ----------------------------------
def test_a_directory_event_is_not_recorded_but_a_file_is(root):
    """is_interesting only checks parent segments, so the event on the
    directory .../Saved itself would otherwise pass."""
    w = watcher.Watcher([root])
    saved = os.path.join(root, "DemoProject", "Saved")
    os.makedirs(saved)
    assert watcher.is_interesting(w._below_root(saved))   # the filter alone lets it through
    w._record(saved)
    assert w.latest_between(0, time.time() + 1) is None

    f = _touch(os.path.join(root, "DemoProject", "Blender", "ok.blend"))
    w._record(f)
    assert w.latest_between(0, time.time() + 1) == f


def test_a_real_directory_creation_is_not_recorded_end_to_end(root):
    w = watcher.Watcher([root])
    w.start()
    try:
        t0 = time.time() - 0.1     # mtime can lag the clock (coarse ~16ms NTFS timer tick)
        os.makedirs(os.path.join(root, "DemoProject", "Saved"))
        time.sleep(1.0)
        assert w.latest_between(t0, time.time()) is None
        # Positive control (see test_ignores_a_generated_file).
        ok = os.path.join(root, "DemoProject", "real.txt")
        with open(ok, "w") as f:
            f.write("x")
        assert _settle(w, lambda: w.latest_between(t0, time.time()) is not None)
        assert w.latest_between(t0, time.time()) == ok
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


# -- Review fixes -----------------------------------------------------------
class _Clock:
    """Deterministic stand-in for the time module as watcher sees it."""
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(watcher, "_time", c)
    return c


def test_a_steadily_saved_file_keeps_being_recorded(root, clock):
    """Regression: the debounce window must not slide. Autosave at a ~1s
    cadence used to be recorded once and then suppressed forever."""
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "Blender", "auto.blend"))
    w._record(p)
    first = clock.now
    for _ in range(8):                      # saved every second, 8 seconds
        clock.now += 1.0
        w._record(p)
    # A session that began 0.5s ago must still see the file as current.
    assert w.latest_between(clock.now - 0.5, clock.now) == p
    assert w._last[0] > first


def test_writes_inside_the_debounce_window_are_one_edit(root, clock):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "a.txt"))
    w._record(p)
    stamp = w._last[0]
    clock.now += watcher.DEBOUNCE - 0.5
    w._record(p)
    assert w._last[0] == stamp              # suppressed
    clock.now += 1.0
    w._record(p)                            # window measured from the recorded write
    assert w._last[0] == clock.now


def test_the_debounce_table_is_really_bounded(root, clock):
    w = watcher.Watcher([root])
    proj = os.path.join(root, "DemoProject")
    for i in range(1500):                   # distinct, all fresh (no 60s prune)
        p = os.path.join(proj, f"f{i}.txt")
        with open(p, "w") as f:
            f.write("x")
        clock.now += 0.001
        w._record(p)
    assert len(w._recent) <= watcher._RECENT_MAX
    # The newest entries are the ones kept.
    assert os.path.join(proj, "f1499.txt") in w._recent
    assert os.path.join(proj, "f0.txt") not in w._recent


def test_a_deleted_file_is_not_recorded(root):
    w = watcher.Watcher([root])
    gone = os.path.join(root, "DemoProject", "gone.blend")   # never exists
    w._record(gone)
    assert w.latest_between(0, time.time() + 1) is None


def test_a_removed_directory_event_is_not_recorded(root):
    """isdir() is False once the directory is gone; isfile() still rejects it."""
    w = watcher.Watcher([root])
    w._record(os.path.join(root, "DemoProject", "Saved"))    # does not exist
    assert w.latest_between(0, time.time() + 1) is None


def test_start_watching_returns_none_and_cleans_up_on_failure(root, monkeypatch):
    monkeypatch.setattr(watcher, "INSTANCE", None)
    stopped = []
    real_stop = watcher.Watcher.stop

    def start_boom(self):
        t = watcher._RootThread(self.roots[0], self._record)
        t.start()
        self._threads.append(t)             # one thread already running...
        raise RuntimeError("can't start new thread")   # ...then the failure

    def spy_stop(self):
        stopped.append(list(self._threads))
        real_stop(self)

    monkeypatch.setattr(watcher.Watcher, "start", start_boom)
    monkeypatch.setattr(watcher.Watcher, "stop", spy_stop)
    assert watcher.start_watching([root]) is None
    assert watcher.INSTANCE is None
    assert stopped and stopped[0]
    assert not any(t.is_alive() for t in stopped[0])


def test_start_watching_sets_instance_on_success(root, monkeypatch):
    monkeypatch.setattr(watcher, "INSTANCE", None)
    w = watcher.start_watching([root])
    try:
        assert w is watcher.INSTANCE and w.roots == [root]
    finally:
        w.stop()


# -- Readiness: start() returns only once the watches are live ---------------
def test_start_does_not_return_before_the_watch_is_live(root):
    """The race: write immediately after start(), with no sleep. Before the
    readiness wait this lost the event whenever the thread was slow to open
    its handle."""
    w = watcher.Watcher([root])
    w.start()
    try:
        assert all(t.ready.is_set() for t in w._threads)
        t0 = time.time() - 0.1     # mtime can lag the clock (coarse ~16ms NTFS timer tick)
        target = os.path.join(root, "DemoProject", "Blender", "instant.blend")
        with open(target, "w") as f:
            f.write("x")
        assert _settle(w, lambda: w.latest_between(t0, time.time()) is not None,
                       timeout=1.0)
        assert w.latest_between(t0, time.time()) == target
    finally:
        w.stop()


def test_a_root_that_fails_to_open_does_not_block_start(root, monkeypatch):
    def boom(*a, **k):
        raise OSError("access denied")
    monkeypatch.setattr(watcher.win32file, "CreateFile", boom)
    w = watcher.Watcher([root])
    began = time.monotonic()
    w.start()
    elapsed = time.monotonic() - began
    try:
        assert elapsed < watcher.READY_TIMEOUT / 4
        assert w.roots == [root]
        assert len(w._threads) == 1
        w._threads[0].join(2.0)
        assert not w._threads[0].is_alive()
    finally:
        w.stop()


# -- mtime stamping: the write time, not the delivery time ------------------
def _set_mtime(path, ts):
    os.utime(path, (ts, ts))


def test_event_is_stamped_with_the_file_mtime_not_the_delivery_time(root, clock):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "Blender", "car.blend"))
    _set_mtime(p, clock.now - 5)                 # saved 5s ago
    w._record(p)
    assert w._last == (clock.now - 5, p)
    # So it falls in a window that closed before "now", and not in a later one.
    assert w.latest_between(clock.now - 30, clock.now - 4) == p
    assert w.latest_between(clock.now - 3, clock.now) is None


def test_an_ancient_mtime_is_clamped_to_the_slack_floor(root, clock):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "restored.blend"))
    _set_mtime(p, clock.now - 3600)
    w._record(p)
    assert w._last[0] == clock.now - watcher.MTIME_SLACK


def test_a_future_mtime_is_clamped_to_now(root, clock):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "skewed.blend"))
    _set_mtime(p, clock.now + 7200)
    w._record(p)
    assert w._last[0] == clock.now


def test_a_path_that_vanishes_before_the_stat_is_skipped(root, monkeypatch):
    w = watcher.Watcher([root])
    p = _touch(os.path.join(root, "DemoProject", "fleeting.blend"))

    def gone(path, *a, **k):
        raise FileNotFoundError(path)

    monkeypatch.setattr(watcher.os, "stat", gone)
    w._record(p)                                 # must not raise
    assert w._last is None


def test_a_stale_mtime_never_displaces_a_fresh_save(root, clock):
    """mtime is not monotonic across events: a copied/restored file carries an
    old mtime and must not overwrite the slot holding a fresh save."""
    w = watcher.Watcher([root])
    fresh = _touch(os.path.join(root, "DemoProject", "a.blend"))
    _set_mtime(fresh, clock.now - 0.004)
    w._record(fresh)
    copied = _touch(os.path.join(root, "DemoProject", "copied.blend"))
    _set_mtime(copied, clock.now - 86400)         # clamped to now - 60
    w._record(copied)
    assert w._last[1] == fresh
    assert w.latest_between(clock.now - 30, clock.now) == fresh
    assert copied in w._recent                    # debounce still saw it


def test_a_newer_event_still_replaces_the_slot(root, clock):
    w = watcher.Watcher([root])
    a = _touch(os.path.join(root, "DemoProject", "a.blend"))
    b = _touch(os.path.join(root, "DemoProject", "b.blend"))
    _set_mtime(a, clock.now - 10)
    w._record(a)
    _set_mtime(b, clock.now - 2)
    w._record(b)
    assert w._last == (clock.now - 2, b)


# -- following the saved folders ----------------------------------------------
@pytest.fixture
def following(tmp_path, monkeypatch):
    import database
    import settings
    monkeypatch.setattr(watcher, "INSTANCE", None)
    monkeypatch.setattr(settings, "_listeners", {})
    database.init_db()
    a, b = tmp_path / "A", tmp_path / "B"
    a.mkdir(), b.mkdir()
    settings.set("project_roots", [{"path": str(a), "kind": "single"}])
    watcher.follow_settings()
    yield a, b, settings
    if watcher.INSTANCE:
        watcher.INSTANCE.stop()


def test_changing_folders_watches_the_new_one_only(following):
    a, b, settings = following
    t0 = time.time() - 0.1
    (a / "one.txt").write_text("x")
    assert _settle(watcher, lambda: watcher.latest_between(t0, time.time()))
    old = watcher.INSTANCE
    settings.set("project_roots", [{"path": str(b), "kind": "single"}])
    assert watcher.INSTANCE is not old and old._threads == []
    (a / "two.txt").write_text("x")
    time.sleep(0.5)
    assert watcher.latest_between(t0, time.time()) is None
    (b / "three.txt").write_text("x")
    assert _settle(watcher, lambda: watcher.latest_between(t0, time.time()))
    assert watcher.latest_between(t0, time.time()).endswith("three.txt")


def test_restart_failure_leaves_tracking_alive(following, monkeypatch):
    def boom(self):
        raise RuntimeError("no threads")
    monkeypatch.setattr(watcher.Watcher, "start", boom)
    assert watcher.restart() is False
    assert watcher.latest_between(0, time.time() + 1) is None


def test_a_project_folder_named_like_a_build_folder_still_counts(tmp_path):
    r = tmp_path / "Build"
    r.mkdir()
    w = watcher.Watcher([{"path": str(r), "kind": "single"}])
    p = _touch(str(r / "plan.docx"))
    w._record(p)
    assert w.latest_between(0, time.time() + 1) == p


def _seen(folder, name):
    t0 = time.time() - 0.1
    (folder / name).write_text("x")
    return _settle(watcher, lambda: (watcher.latest_between(t0, time.time()) or "")
                   .endswith(name))


def test_a_folder_that_appears_later_is_picked_up(following, tmp_path):
    a, _b, settings = following
    late = tmp_path / "Late"
    settings.set("project_roots", [{"path": str(a), "kind": "single"},
                                   {"path": str(late), "kind": "single"}])
    healthy = watcher.INSTANCE._threads[0]
    late.mkdir()
    watcher.check()
    assert _seen(late, "new.txt")
    assert healthy.is_alive() and healthy in watcher.INSTANCE._threads
    before = list(watcher.INSTANCE._threads)
    watcher.check()
    assert watcher.INSTANCE._threads == before


def test_a_watch_that_ended_is_started_again(following):
    a, _b, _settings = following
    watcher.INSTANCE._threads[0].stop()                      # as an unplugged drive does
    watcher.check()
    assert len(watcher.INSTANCE._threads) == 1
    assert _seen(a, "back.txt")


def test_a_watcher_that_failed_to_start_is_tried_again(following, monkeypatch):
    a, _b, _settings = following
    watcher.INSTANCE.stop()
    monkeypatch.setattr(watcher, "INSTANCE", None)
    watcher.check()
    assert _seen(a, "again.txt")


def test_the_scheduler_checks_the_folders_even_if_other_work_fails(monkeypatch):
    import scheduler
    s = scheduler.Scheduler()
    checked = []
    monkeypatch.setattr(scheduler.watcher, "check", lambda: checked.append(1))
    monkeypatch.setattr(s, "_maybe_carry_over", lambda: None)

    def fail():
        s._stop.set()
        raise RuntimeError("report failed")
    monkeypatch.setattr(s, "_maybe_report", fail)
    s.run()
    assert checked == [1]
