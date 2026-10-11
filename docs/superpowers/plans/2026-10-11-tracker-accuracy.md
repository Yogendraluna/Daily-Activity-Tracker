# Tracker Accuracy (Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the tracker learn what project you are working on from the real file path on disk instead of guessing from the window title, and stop counting games as work.

**Architecture:** A daemon thread per declared project root runs a blocking `ReadDirectoryChangesW` and records the most recent *interesting* file write. When the tracker closes an activity session it asks the watcher whether an interesting write happened during that session's lifetime; if so the project comes from the path (`<Root>\<Project>\…`) and is stored along with the full path and a `source` marker. When no write occurred, the existing title heuristic is untouched. Separately, games are detected from their install location and routed to a new `Leisure` category that is excluded from work totals.

**Tech Stack:** Python 3, pywin32 (`win32file`, `win32con` — already a dependency), psutil (already a dependency), sqlite3, pytest.

**Spec:** [docs/superpowers/specs/2026-10-04-knowledge-base-design.md](../specs/2026-10-04-knowledge-base-design.md) — Phase 1 only. Phases 2 (nested reports) and 3 (Obsidian export) are out of scope for this plan.

## Global Constraints

- **Windows only.** `ReadDirectoryChangesW` via pywin32. No new third-party dependency may be added to `requirements.txt`.
- **No network access.** Nothing in this phase may make an outbound request.
- **Project roots, exactly these two** (user-confirmed 2026-10-04): `D:\BlenderProjects`, `D:\Script`. Roots are config, user-editable.
- **Never watched**, even if added by hand later: `D:\EpicGame`, `D:\Games`, `D:\GOG`, `D:\D5 WorkSpace`, and the Obsidian vault `D:\Ideogram`. These are engine installs, asset libraries and games.
- **Project = folder level 2 beneath a root. Tool = the focused process, never the folder name.**
- **Additive schema only.** Follow the existing `PRAGMA table_info` guard pattern at [database.py:166](../../../database.py). No backfill of the 21,923 historic rows.
- **A watcher failure must never break tracking.** Every watcher interaction from `tracker.py` is wrapped; on error the title heuristic stands.
- **Never touch the live app on `:8765`.** Verification uses a throwaway server on `:8766`, throwaway days like `1999-01-01` cleared afterwards, and a full app restart after any Python change.
- **Do not reintroduce real client or project names into tracked source files.** Test fixtures use the folder names already visible on disk (`Beetle Car`, `Expo-Tracker`) or invented ones.

## Review Focus

These are the failure modes the spec implies but which no task's happy path exercises. Each has a test assigned to the task that owns the code.

1. **A file sitting directly in a root** (`D:\Script\README.md`) has no project folder — must return `None`, not a project named `README.md`. *(Task 2)*
2. **Nested roots** — if both `D:\Script` and `D:\Script\Sub` are declared, the longest match must win, or projects get attributed to the wrong parent. *(Task 2)*
3. **A root that does not exist or is a disconnected drive** must be logged and skipped at startup, never fatal — the tracker has to keep running. *(Task 5)*
4. **A write that happens while a different app is focused** must not be attributed to the current session. This is the correlation's central risk. *(Task 6)*
5. **`ReadDirectoryChangesW` buffer overflow** (a large checkout, a build) returns an empty result set and silently drops events — the thread must survive and keep watching rather than fall out of its loop. *(Task 5)*

---

### Task 1: Test infrastructure

The project has no `tests/` directory. This task creates one and proves it runs. No production code changes.

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `pytest.ini`
- Modify: `requirements.txt`
- Modify: `.gitignore`

**Interfaces:**
- Consumes: nothing.
- Produces: a `tests/` package importable from the repo root; `pytest` runnable as `python -m pytest`.

- [ ] **Step 1: Create the pytest config**

`pytest.ini`:

```ini
[pytest]
testpaths = tests
python_files = test_*.py
addopts = -q
```

- [ ] **Step 2: Create the test package and conftest**

`tests/__init__.py` — empty file.

`tests/conftest.py`:

```python
"""Make the repo root importable so tests can `import projects`, `import tracker`.

The app is a flat module layout with no package, so without this pytest cannot
resolve the imports when run from anywhere but the root.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
```

- [ ] **Step 3: Write a test that proves the harness works**

`tests/test_harness.py`:

```python
def test_repo_root_is_importable():
    import config
    assert config.APP_NAME == "Daily Activity Tracker"
```

- [ ] **Step 4: Run it**

Run: `python -m pytest tests/test_harness.py -v`
Expected: PASS, 1 test.

- [ ] **Step 5: Record pytest as a dev dependency**

Append to `requirements.txt`:

```
# Dev only — the app itself does not import pytest.
pytest>=8.0
```

- [ ] **Step 6: Keep pytest cache out of git**

Append to `.gitignore`:

```
.pytest_cache/
```

- [ ] **Step 7: Commit**

```bash
git add pytest.ini tests/ requirements.txt .gitignore
git commit -m "test: add pytest harness"
```

---

### Task 2: `projects.py` — path to project resolution

Pure functions, no Windows API, no I/O beyond reading config. This is the piece everything else depends on.

**Files:**
- Create: `projects.py`
- Create: `tests/test_projects.py`
- Modify: `config.py`

**Interfaces:**
- Consumes: `config.PROJECT_ROOTS` (list of str).
- Produces:
  - `projects.ProjectRef` — `NamedTuple(project: str, root: str)`
  - `projects.resolve(path: str, roots: list[str] | None = None) -> ProjectRef | None`
  - `projects.active_roots(roots: list[str] | None = None) -> list[str]` — declared roots that exist on disk and are not in the never-watch set.

- [ ] **Step 1: Write the failing tests**

`tests/test_projects.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_projects.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'projects'`

- [ ] **Step 3: Add the roots to config**

Insert into `config.py` after the `REPORTS_DIR.mkdir(...)` line:

```python
# ---------------------------------------------------------------------------
# Project roots
#
# Folders whose SECOND level is a project: <Root>\<Project>\...  The watcher
# only looks inside these, and a file write anywhere under <Project> is
# attributed to that project. Anything not listed here is invisible to it.
#
# The tool is taken from the focused application, never from the folder name:
# the third level is sometimes a tool (Blender, Unreal_Engine) but just as
# often an asset type (FBX, Texture, Render, HDRI, PureRef).
# ---------------------------------------------------------------------------
PROJECT_ROOTS = [
    r"D:\BlenderProjects",
    r"D:\Script",
]

# Never watched, even if someone adds them to PROJECT_ROOTS. These are engine
# installs, marketplace asset libraries, games and the Obsidian vault —
# watching them would log every shader-cache write and invent a project
# called "UE_5.6".
NEVER_WATCH = [
    r"D:\EpicGame",
    r"D:\Games",
    r"D:\GOG",
    r"D:\D5 WorkSpace",
    r"D:\Ideogram",
]
```

- [ ] **Step 4: Write the implementation**

`projects.py`:

```python
"""Map a file path to the project it belongs to.

The convention on disk is <Root>\\<Project>\\<anything>, so the project is the
first path segment beneath a declared root. Pure functions only — no Windows
API and no filesystem access except the existence check in active_roots().
"""
import os
from typing import NamedTuple

from config import NEVER_WATCH, PROJECT_ROOTS


class ProjectRef(NamedTuple):
    project: str
    root: str


def _norm(p):
    """Comparable form of a path: absolute, normalised separators, case-folded.

    normcase() lowercases on Windows and leaves length unchanged, so an offset
    into the normalised string is also a valid offset into the original — which
    is how resolve() recovers the project's real casing.
    """
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def active_roots(roots=None):
    """Declared roots that are usable: not in NEVER_WATCH, and present on disk.

    A root on a disconnected drive is skipped rather than fatal — the tracker
    has to keep running without it.
    """
    roots = PROJECT_ROOTS if roots is None else roots
    banned = {_norm(b) for b in NEVER_WATCH}
    out = []
    for r in roots:
        n = _norm(r)
        if n in banned or any(n.startswith(b + os.sep) for b in banned):
            continue
        if not os.path.isdir(r):
            continue
        out.append(r)
    return out


def resolve(path, roots=None):
    """ProjectRef for a path under a declared root, else None.

    Returns None when the path IS a root, when it sits directly inside one
    (no project folder above it), or when no root matches.
    """
    if not path:
        return None
    roots = PROJECT_ROOTS if roots is None else roots
    target = _norm(path)
    original = os.path.normpath(os.path.abspath(path))

    best = None                       # (normalised root, declared root)
    for r in roots:
        n = _norm(r)
        # The separator matters: D:\Scripts must not match the root D:\Script.
        if not target.startswith(n + os.sep):
            continue
        if best is None or len(n) > len(best[0]):
            best = (n, r)
    if best is None:
        return None

    rel = original[len(best[0]) + 1:]
    parts = [p for p in rel.split(os.sep) if p]
    if len(parts) < 2:
        # A file lying loose in the root has no project folder above it.
        return None
    return ProjectRef(project=parts[0], root=best[1])
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_projects.py -v`
Expected: PASS, 11 tests.

- [ ] **Step 6: Commit**

```bash
git add projects.py tests/test_projects.py config.py
git commit -m "feat: resolve a file path to its project via declared roots"
```

---

### Task 3: The noise filter

Unreal writes thousands of files per session into `Saved/`, `Intermediate/` and `DerivedDataCache/`. Without this filter the watcher is worse than the title heuristic, because it would confidently attribute a project to every background cache flush.

**Files:**
- Create: `tests/test_watcher_filter.py`
- Create: `watcher.py` (filter only; the thread arrives in Task 5)

**Interfaces:**
- Consumes: nothing.
- Produces: `watcher.is_interesting(path: str) -> bool`

- [ ] **Step 1: Write the failing tests**

`tests/test_watcher_filter.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_watcher_filter.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'watcher'`

- [ ] **Step 3: Write the filter**

`watcher.py`:

```python
"""Watch declared project roots for file writes, so the tracker can learn the
real path of what is being worked on instead of guessing from a window title.

Only the filter lives here for now; the watching thread is added alongside it.
"""
import os

# Whole path segments that mean "generated, not authored". Matched case-folded
# against each segment, never as a substring: a project called "Saved Game" is
# authored work and must survive.
IGNORED_SEGMENTS = {
    ".git", ".hg", ".svn", ".vs", ".idea", ".gradle",
    "__pycache__", "node_modules", "venv", ".venv", "env",
    "saved", "intermediate", "deriveddatacache", "binaries", "build", "obj",
    "bin", "dist", ".next", ".cache", "logs",
}

# Extensions that are never the thing you were working on.
IGNORED_SUFFIXES = (
    ".tmp", ".temp", ".lock", ".bak", ".log", ".pyc", ".pyo",
    ".blend1", ".blend2", ".blend3", ".autosave", ".asv",
    ".crdownload", ".part", ".partial", ".swp", ".swo", ".ldb", ".db-journal",
)

# Filename prefixes used by editors and Office for lock / scratch files.
IGNORED_PREFIXES = ("~$", "~", ".#", ".~lock.")


def is_interesting(path):
    """True if this write plausibly represents work the user did."""
    if not path:
        return False
    norm = str(path).replace("/", os.sep)
    name = os.path.basename(norm)
    if not name:
        return False

    low = name.lower()
    if low.endswith(IGNORED_SUFFIXES):
        return False
    if any(name.startswith(p) for p in IGNORED_PREFIXES):
        return False

    head = os.path.dirname(norm)
    for seg in head.split(os.sep):
        if seg.lower() in IGNORED_SEGMENTS:
            return False
    return True
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_watcher_filter.py -v`
Expected: PASS, 12 tests.

- [ ] **Step 5: Commit**

```bash
git add watcher.py tests/test_watcher_filter.py
git commit -m "feat: filter generated files out of watcher events"
```

---

### Task 4: Leisure classification

Cs2 at 73.2h is currently category `Other` and counted as work. This routes games to a `Leisure` category that the summariser excludes.

**Files:**
- Modify: `classifier.py`
- Modify: `summarizer.py:150` (the `NON_WORK_CATEGORIES` set)
- Modify: `config.py`
- Create: `tests/test_leisure.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `classifier.classify(exe, title, url=None, exe_path=None)` — the new fourth parameter is optional and defaults to `None`, so every existing call site keeps working unchanged.

- [ ] **Step 1: Write the failing tests**

`tests/test_leisure.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_leisure.py -v`
Expected: FAIL — `TypeError: classify() got an unexpected keyword argument 'exe_path'`

- [ ] **Step 3: Add the user override list to config**

Insert into `config.py`, after the `NEVER_WATCH` block:

```python
# Extra executables to treat as leisure, beyond the built-in list and the
# game-library detection. Lowercase exe names, e.g. "someindiegame.exe".
EXTRA_LEISURE_EXES = []
```

- [ ] **Step 4: Add the leisure detection to classifier.py**

Insert after the `BROWSER_EXES` definition:

```python
from config import EXTRA_LEISURE_EXES

# Known games seen on this machine, plus the obvious launchers' own clients.
# A user-editable list in config.py extends it.
LEISURE_EXES = {
    "cs2.exe", "csgo.exe", "rustclient.exe", "gta5_enhanced.exe", "gta5.exe",
    "b1-win64-shipping.exe", "batmanak.exe", "steam.exe", "steamwebhelper.exe",
    "epicgameslauncher.exe", "galaxyclient.exe", "eadesktop.exe",
    "battle.net.exe", "riotclientservices.exe",
} | {e.strip().lower() for e in EXTRA_LEISURE_EXES if e and e.strip()}

# Substrings of an executable's full path that mean "installed as a game".
# Each entry is bounded by separators so "\games\" cannot match a project
# folder called "MyGames". Matched case-folded against a path whose slashes
# have been normalised. Only consulted for an exe that is NOT in APP_MAP, so
# a Steam-installed Blender stays Blender.
GAME_LIBRARY_MARKERS = (
    os.sep + "steamapps" + os.sep + "common" + os.sep,
    os.sep + "epic games" + os.sep,
    os.sep + "games" + os.sep,
    os.sep + "gog galaxy" + os.sep + "games" + os.sep,
    os.sep + "ea games" + os.sep,
    os.sep + "origin games" + os.sep,
    os.sep + "riot games" + os.sep,
    os.sep + "ubisoft" + os.sep,
)


def _is_leisure(exe_l, exe_path):
    """True when this executable is a game rather than a tool."""
    if exe_l in LEISURE_EXES:
        return True
    if not exe_path:
        return False
    p = str(exe_path).lower().replace("/", os.sep)
    return any(m in p for m in GAME_LIBRARY_MARKERS)
```

- [ ] **Step 5: Use it in classify()**

Replace the body of `classify()` in `classifier.py` with:

```python
def classify(exe, title, url=None, exe_path=None):
    """Return (app_name, category, project).

    `exe_path` is the executable's full path when known. It is only consulted
    for an exe that is NOT in APP_MAP, so a game-library install of a real tool
    is still classified as that tool.
    """
    exe_l = (exe or "").lower()
    app_name, category = APP_MAP.get(exe_l, (None, None))
    if app_name is None:
        base = os.path.splitext(exe_l)[0] if exe_l else "Unknown"
        app_name = base.replace("_", " ").title() if base else "Unknown"
        category = "Leisure" if _is_leisure(exe_l, exe_path) else "Other"
    if exe_l in BROWSER_EXES and url:
        import browser_url
        site = browser_url.site_name(url)
        if site:
            return app_name, category, site
    project = infer_project(exe_l, title or "", app_name)
    return app_name, category, project
```

Then give the known games friendly names by adding them to `APP_MAP` — this is
what makes `test_known_game_exe_is_leisure` assert `app == "Counter-Strike 2"`:

```python
    "cs2.exe": ("Counter-Strike 2", "Leisure"),
    "rustclient.exe": ("Rust", "Leisure"),
    "gta5_enhanced.exe": ("GTA V", "Leisure"),
    "steam.exe": ("Steam", "Leisure"),
    "steamwebhelper.exe": ("Steam", "Leisure"),
    "epicgameslauncher.exe": ("Epic Games Launcher", "Leisure"),
```

- [ ] **Step 6: Exclude Leisure from work in the summariser**

In `summarizer.py`, change:

```python
NON_WORK_CATEGORIES = {"Music", "System"}
```

to:

```python
# Categories that are never "work done" (background / entertainment / OS noise).
# Leisure still appears in the Today breakdown — the hours are real and hiding
# them would be dishonest — but it is kept out of the AI context, the work-done
# list and anything exported downstream.
NON_WORK_CATEGORIES = {"Music", "System", "Leisure"}
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python -m pytest tests/test_leisure.py -v`
Expected: PASS, 9 tests.

- [ ] **Step 8: Run the whole suite to check nothing regressed**

Run: `python -m pytest -v`
Expected: PASS, all tests.

- [ ] **Step 9: Commit**

```bash
git add classifier.py summarizer.py config.py tests/test_leisure.py
git commit -m "feat: classify games as Leisure and exclude them from work totals"
```

---

### Task 5: The watcher thread

**Files:**
- Modify: `watcher.py`
- Create: `tests/test_watcher_thread.py`

**Interfaces:**
- Consumes: `watcher.is_interesting()` (Task 3), `projects.active_roots()` (Task 2).
- Produces:
  - `watcher.Watcher()` — `.start()`, `.stop()`, `.latest_between(start_ts, end_ts) -> str | None`, `.roots -> list[str]`
  - `watcher.INSTANCE` — module-level, set by `start_watching()`, read by the tracker.
  - `watcher.start_watching(roots=None) -> Watcher`

- [ ] **Step 1: Write the failing tests**

`tests/test_watcher_thread.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_watcher_thread.py -v`
Expected: FAIL — `AttributeError: module 'watcher' has no attribute 'Watcher'`

- [ ] **Step 3: Implement the thread**

Append to `watcher.py`:

```python
import threading
import time as _time

import win32con
import win32file

from applog import get_logger

_log = get_logger("watcher")

# A write is only attributed if it lands inside the session that was open at
# the time, so the watcher only ever needs the most recent one. Keeping a
# single slot rather than a queue means there is no buffer to grow or drain.
_FILE_LIST_DIRECTORY = 0x0001

_NOTIFY = (win32con.FILE_NOTIFY_CHANGE_FILE_NAME
           | win32con.FILE_NOTIFY_CHANGE_DIR_NAME
           | win32con.FILE_NOTIFY_CHANGE_LAST_WRITE)

# Writes to the same path closer together than this are one edit, not several.
DEBOUNCE = 2.0

INSTANCE = None


class _RootThread(threading.Thread):
    """Blocking ReadDirectoryChangesW over one root subtree."""

    def __init__(self, root, on_write):
        super().__init__(daemon=True, name=f"watch:{os.path.basename(root)}")
        self.root = root
        self._on_write = on_write
        self._handle = None
        self._stopping = threading.Event()

    def run(self):
        try:
            self._handle = win32file.CreateFile(
                self.root, _FILE_LIST_DIRECTORY,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE
                | win32con.FILE_SHARE_DELETE,
                None, win32con.OPEN_EXISTING,
                win32con.FILE_FLAG_BACKUP_SEMANTICS, None)
        except Exception as e:
            _log.warning("cannot watch %s: %s", self.root, e)
            return

        _log.info("watching %s", self.root)
        while not self._stopping.is_set():
            try:
                results = win32file.ReadDirectoryChangesW(
                    self._handle, 65536, True, _NOTIFY, None, None)
            except Exception:
                # Raised when stop() closes the handle out from under us, and
                # on genuine errors. Either way this root is finished.
                break
            # An overflowed buffer comes back empty: events were dropped, but
            # the thread must keep watching rather than die.
            for _action, rel in results or []:
                try:
                    self._on_write(os.path.join(self.root, rel))
                except Exception:
                    _log.exception("watcher callback failed")
        self._close()

    def _close(self):
        h, self._handle = self._handle, None
        if h:
            try:
                win32file.CloseHandle(h)
            except Exception:
                pass

    def stop(self):
        self._stopping.set()
        self._close()           # unblocks ReadDirectoryChangesW


class Watcher:
    """Remembers the most recent interesting write across all roots."""

    def __init__(self, roots=None):
        from projects import active_roots
        self.roots = active_roots(roots)
        self._threads = []
        self._lock = threading.Lock()
        self._last = None               # (ts, path)
        self._recent = {}               # path -> ts, for debouncing

    def _record(self, path):
        if not is_interesting(path):
            return
        now = _time.time()
        with self._lock:
            prev = self._recent.get(path)
            if prev is not None and now - prev < DEBOUNCE:
                self._recent[path] = now
                return
            self._recent[path] = now
            if len(self._recent) > 512:          # bound the debounce table
                cutoff = now - 60
                self._recent = {k: v for k, v in self._recent.items() if v > cutoff}
            self._last = (now, path)

    def start(self):
        for r in self.roots:
            t = _RootThread(r, self._record)
            t.start()
            self._threads.append(t)
        return self

    def stop(self):
        for t in self._threads:
            t.stop()
        for t in self._threads:
            t.join(timeout=2.0)
        self._threads = []

    def latest_between(self, start_ts, end_ts):
        """The newest interesting path written in [start_ts, end_ts], else None."""
        with self._lock:
            if not self._last:
                return None
            ts, path = self._last
        return path if start_ts <= ts <= end_ts else None


def start_watching(roots=None):
    """Start the shared watcher. Safe to call when no root is usable."""
    global INSTANCE
    INSTANCE = Watcher(roots).start()
    return INSTANCE


def latest_between(start_ts, end_ts):
    """Module-level accessor the tracker uses; never raises."""
    try:
        return INSTANCE.latest_between(start_ts, end_ts) if INSTANCE else None
    except Exception:
        return None
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_watcher_thread.py -v`
Expected: PASS, 7 tests.

- [ ] **Step 5: Run the whole suite**

Run: `python -m pytest -v`
Expected: PASS, all tests.

- [ ] **Step 6: Commit**

```bash
git add watcher.py tests/test_watcher_thread.py
git commit -m "feat: watch project roots for file writes"
```

---

### Task 6: Schema and correlation

The project must be resolved **at flush, not at open**, because the file write usually happens after the app gains focus — you focus Blender, then save three minutes later.

**Files:**
- Modify: `database.py` (schema, migration, `add_activity`)
- Modify: `tracker.py` (`_flush`, `_foreground`, `_tick`)
- Create: `tests/test_correlation.py`
- Create: `tests/test_migration.py`

**Interfaces:**
- Consumes: `projects.resolve()` (Task 2), `watcher.latest_between()` (Task 5).
- Produces: `database.add_activity(day, app, title, category, project, start_ts, end_ts, is_idle, url=None, path=None, source=None)` — both new parameters optional and keyword-only in practice, so existing call sites are unaffected.

- [ ] **Step 1: Write the failing migration test**

`tests/test_migration.py`:

```python
import shutil
import sqlite3

import database


def _cols(path, table):
    conn = sqlite3.connect(path)
    try:
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    finally:
        conn.close()


def test_migration_adds_columns_to_a_fresh_db(tmp_path, monkeypatch):
    db = tmp_path / "fresh.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    cols = _cols(str(db), "activity")
    assert "path" in cols
    assert "source" in cols


def test_migration_preserves_existing_rows(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    database.add_activity("1999-01-01", "Blender", "t", "3D / Modeling",
                          "Old Project", 1000.0, 1060.0, 0)
    before = database.get_activity("1999-01-01")
    assert len(before) == 1

    database.init_db()                       # idempotent re-run
    after = database.get_activity("1999-01-01")
    assert len(after) == 1
    assert after[0]["project"] == "Old Project"
    assert after[0]["source"] is None        # historic rows stay unmarked


def test_add_activity_stores_path_and_source(tmp_path, monkeypatch):
    db = tmp_path / "x.db"
    monkeypatch.setattr(database, "DB_PATH", str(db))
    database.init_db()
    database.add_activity("1999-01-02", "Blender", "t", "3D / Modeling",
                          "Beetle Car", 1000.0, 1060.0, 0,
                          path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend",
                          source="path")
    row = database.get_activity("1999-01-02")[0]
    assert row["source"] == "path"
    assert row["path"].endswith("car.blend")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python -m pytest tests/test_migration.py -v`
Expected: FAIL — `assert 'path' in cols`

- [ ] **Step 3: Add the columns**

In `database.py`, inside the `CREATE TABLE IF NOT EXISTS activity (...)` block, add two columns after `url TEXT,`:

```sql
                path      TEXT,
                source    TEXT,
```

Then in the migration block (after the existing `url` guard around line 168), add:

```python
        if "path" not in acols:
            # Full path of the file being worked on, when the watcher saw one.
            conn.execute("ALTER TABLE activity ADD COLUMN path TEXT")
        if "source" not in acols:
            # How `project` was derived: 'path' (a real file write) or 'title'
            # (the window-title heuristic). NULL means pre-watcher.
            conn.execute("ALTER TABLE activity ADD COLUMN source TEXT")
```

- [ ] **Step 4: Widen add_activity**

Replace `add_activity` in `database.py` with:

```python
def add_activity(day, app, title, category, project, start_ts, end_ts, is_idle,
                 url=None, path=None, source=None):
    duration = max(0, int(round(end_ts - start_ts)))
    if duration <= 0:
        return
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO activity
               (day, app, title, category, project, url, path, source,
                start_ts, end_ts, duration, is_idle)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (day, app, title, category, project, url, path, source,
             start_ts, end_ts, duration, int(is_idle)),
        )
```

- [ ] **Step 5: Run the migration tests**

Run: `python -m pytest tests/test_migration.py -v`
Expected: PASS, 3 tests.

- [ ] **Step 6: Write the failing correlation tests**

`tests/test_correlation.py`:

```python
import time

import tracker


class FakeWatcher:
    """Stands in for the real watcher: one scripted event at a chosen time."""

    def __init__(self, ts=None, path=None):
        self.ts, self.path = ts, path

    def latest_between(self, start_ts, end_ts):
        if self.path is None:
            return None
        return self.path if start_ts <= self.ts <= end_ts else None


def _tracker_with(monkeypatch, fake):
    monkeypatch.setattr(tracker.watcher, "INSTANCE", fake)
    t = tracker.Tracker.__new__(tracker.Tracker)      # no thread, no hooks
    t._cur = None
    t._written = 0
    return t


def _session(t, start, app="Blender", project="GuessedFromTitle"):
    t._cur = {"day": "1999-01-01", "app": app, "title": "x",
              "category": "3D / Modeling", "project": project,
              "start": start, "is_idle": False, "url": None}


def test_path_write_during_the_session_wins(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60)
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "Beetle Car"
    assert source == "path"
    assert path.endswith("car.blend")


def test_no_write_falls_back_to_the_title_guess(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher())
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert path is None
    assert source == "title"


# -- Review Focus 4: a write while another app was focused ------------------
def test_a_write_before_the_session_started_is_not_attributed(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 500,                 # during the PREVIOUS session
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"


def test_a_write_outside_every_root_falls_back(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10, path=r"C:\Users\lunay\Downloads\x.png")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"


def test_idle_sessions_are_never_given_a_project(monkeypatch):
    now = time.time()
    fake = FakeWatcher(ts=now - 10,
                       path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend")
    t = _tracker_with(monkeypatch, fake)
    _session(t, start=now - 60, app="(idle)", project=None)
    t._cur["is_idle"] = True
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project is None
    assert path is None
    assert source is None


def test_a_broken_watcher_never_breaks_the_flush(monkeypatch):
    class Exploding:
        def latest_between(self, a, b):
            raise RuntimeError("boom")

    now = time.time()
    t = _tracker_with(monkeypatch, Exploding())
    _session(t, start=now - 60, project="GuessedFromTitle")
    project, path, source = t._resolve_project(t._cur, now,
                                               roots=[r"D:\BlenderProjects"])
    assert project == "GuessedFromTitle"
    assert source == "title"
```

- [ ] **Step 7: Run it to verify it fails**

Run: `python -m pytest tests/test_correlation.py -v`
Expected: FAIL — `AttributeError: 'Tracker' object has no attribute '_resolve_project'`

- [ ] **Step 8: Add the resolver and use it in _flush**

In `tracker.py`, add to the imports:

```python
import projects
import watcher
```

Add this method to `Tracker`, directly above `_flush`:

```python
    def _resolve_project(self, c, end_ts, roots=None):
        """(project, path, source) for a session about to be written.

        Resolved at FLUSH rather than at open: the file write usually happens
        after the app takes focus — you focus Blender, then save three minutes
        later. A write is only attributed when it lands inside this session's
        own lifetime, so a write made while another app was focused belongs to
        that session, not this one.

        Any failure here falls back to the title heuristic. An inaccurate
        project is a bad report; a raised exception is a lost one.
        """
        if c["is_idle"]:
            return None, None, None
        try:
            hit = watcher.latest_between(c["start"], end_ts)
            if hit:
                ref = projects.resolve(hit, roots)
                if ref:
                    return ref.project, hit, "path"
        except Exception:
            _log.exception("project resolution failed; using the title guess")
        return c["project"], None, "title"
```

Replace `_flush` with:

```python
    def _flush(self):
        c = self._cur
        self._cur = None
        if not c:
            return
        end_ts = _time.time()
        project, path, source = self._resolve_project(c, end_ts)
        add_activity(
            c["day"], c["app"], c["title"], c["category"], project,
            c["start"], end_ts, c["is_idle"], url=c.get("url"),
            path=path, source=source,
        )
        self._written += 1
```

- [ ] **Step 9: Pass the executable path to the classifier**

In `tracker.py`, change `_foreground()` so it also returns the exe's full path,
which Task 4's leisure detection needs. Replace the `exe = ""` block:

```python
        exe, exe_path = "", None
        if pid:
            try:
                p = psutil.Process(pid)
                exe = p.name()
                try:
                    exe_path = p.exe()
                except (psutil.AccessDenied, OSError):
                    exe_path = None          # protected process; name is enough
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                exe = ""
        return exe, title, hwnd, exe_path
```

In `_tick`, update the unpack and both `classify` calls:

```python
        exe, title, hwnd, exe_path = _foreground()
        if not exe:
            return
        app, category, project = classify(exe, title, exe_path=exe_path)
```

and further down:

```python
                if url:
                    app, category, project = classify(exe, title, url,
                                                      exe_path=exe_path)
```

- [ ] **Step 10: Run the correlation tests**

Run: `python -m pytest tests/test_correlation.py -v`
Expected: PASS, 6 tests.

- [ ] **Step 11: Run the whole suite**

Run: `python -m pytest -v`
Expected: PASS, all tests.

- [ ] **Step 12: Commit**

```bash
git add database.py tracker.py tests/test_migration.py tests/test_correlation.py
git commit -m "feat: resolve a session's project from the file path at flush"
```

---

### Task 7: Start the watcher with the app

**Files:**
- Modify: `app.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `watcher.start_watching()` (Task 5).
- Produces: nothing new.

- [ ] **Step 1: Start the watcher with the tracker**

Add `import watcher` to the imports at the top of `app.py`.

In `main()`, at [app.py:179](../../../app.py) — immediately before
`tracker = Tracker()` — add:

```python
    # Started before the tracker so the first session already has a watcher to
    # ask. Safe when no root is usable: it simply records nothing.
    watcher.start_watching()
```

- [ ] **Step 2: Stop it on both shutdown paths**

`app.py` stops the tracker in two places and both need the watcher stopped too,
or its threads keep a directory handle open after quit.

In `on_quit` at [app.py:232](../../../app.py):

```python
    def on_quit(icon, item):
        tracker.stop()
        if watcher.INSTANCE:
            watcher.INSTANCE.stop()
        scheduler.stop()
        icon.stop()
```

In the headless `KeyboardInterrupt` path at [app.py:211](../../../app.py):

```python
        except KeyboardInterrupt:
            tracker.stop()
            if watcher.INSTANCE:
                watcher.INSTANCE.stop()
        return
```

- [ ] **Step 3: Document the roots in the README**

Add to `README.md`, after the "How it works" tracking bullets:

```markdown
- **Project detection** reads the real file path, not the window title. The
  tracker watches the folders listed in `PROJECT_ROOTS` in `config.py` and
  attributes a session to `<Root>\<Project>\…` when a file under one of them
  is written while that app is focused. The tool is taken from the running
  application, so a PNG from `Beetle Car\Render\` opened in Photoshop is
  recorded as *Beetle Car · Photoshop*. Add your own roots there; engine
  installs, game libraries and the Obsidian vault are never watched.
```

- [ ] **Step 4: Verify the app still imports cleanly**

Run: `python -c "import app, tracker, watcher, projects, classifier; print('imports ok')"`
Expected: `imports ok`

- [ ] **Step 5: Run the whole suite**

Run: `python -m pytest -v`
Expected: PASS, all tests.

- [ ] **Step 6: Commit**

```bash
git add app.py README.md
git commit -m "feat: run the project watcher with the app"
```

---

### Task 8: Verify against the real app

No new code. This is the step that proves the feature works outside the tests.

**Files:** none.

- [ ] **Step 1: Restart the app fully**

Quit from the tray icon — not just a browser refresh, because Python changed —
then relaunch with `run.bat`.

- [ ] **Step 2: Confirm the watcher attached**

Run: `python -c "print(open(r'data/tracker.log').read()[-2000:])"`
Expected: a `watching D:\BlenderProjects` line and a `watching D:\Script` line.
A `cannot watch …` warning for a root means that root is unusable; the app must
still be running.

- [ ] **Step 3: Produce a real path-derived session**

Open a file under one of the roots in its normal application, edit it, save it,
and stay in that app for at least a minute. Then switch away so the session
flushes.

- [ ] **Step 4: Confirm it was recorded from the path, not the title**

Run:

```bash
python -c "
import sqlite3
c = sqlite3.connect('file:data/activity.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
for r in c.execute('SELECT app, project, source, path FROM activity WHERE source=\'path\' ORDER BY id DESC LIMIT 5'):
    print(dict(r))
"
```

Expected: at least one row with `source='path'`, the correct `project`, and the
full `path`.

- [ ] **Step 5: Measure the hit rate**

Run:

```bash
python -c "
import sqlite3
c = sqlite3.connect('file:data/activity.db?mode=ro', uri=True)
for src, n in c.execute('SELECT source, COUNT(*) FROM activity WHERE source IS NOT NULL GROUP BY source'):
    print(src, n)
"
```

Record the path-vs-title split. This is the number the spec said to measure
rather than take on trust; it decides whether Phase 3's graph is worth building.

- [ ] **Step 6: Confirm games are no longer counted as work**

Generate a report for a day containing game time and confirm no game appears in
**Work Done**, while the hours still appear in the Today breakdown under
`Leisure`.

- [ ] **Step 7: Clean up any throwaway data**

If a throwaway day such as `1999-01-01` was created during verification, delete
its rows and its `data/reports/1999-01-01.md`.

- [ ] **Step 8: Commit nothing**

This task changes no files. If the hit rate is poor, that is a finding to report
rather than a reason to patch the filter blindly — open it as its own piece of
work with the measured numbers.
