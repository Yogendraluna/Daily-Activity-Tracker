# Setup, Settings, Day Review and Learned Rules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let anyone on Windows set up the tracker without editing code, correct their day, and turn corrections into rules.

**Architecture:** Settings move from `config.py` constants to a `settings` table read through `settings.get()`. Corrections and rules live in their own tables; `effective.day_rows()` applies them over the untouched `activity` rows and becomes the only source for anything shown or reported.

**Tech Stack:** Python 3.13 (Anaconda), Flask, SQLite, pywin32, vanilla JS/CSS, pytest.

**Spec:** `docs/superpowers/specs/2026-12-27-setup-settings-review-rules-design.md` (approved 2026-12-27). Read it before any task; section numbers below (§) refer to it.

## Global Constraints

- Work in `D:\Worktrees\dat-dev` on a new branch `feat/setup-review`, cut from `feat/tracker-accuracy`. It must stay outside `D:\Script`, which the live app watches.
- Never touch the live app on `:8765` or write to its `data/`. Open the live database read-only. Previews run on `:8766` with their own data folder.
- Python: `C:\Users\lunay\anaconda3\python.exe` (`$PY` below). Tests: `$PY -m pytest`.
- No new dependencies. No network access beyond the configured AI server.
- `activity` rows are never updated by this feature.
- No personal paths, project names or client names in tracked files.
- A failure in settings, corrections or rules is logged and falls back; it never stops tracking or hides a day.
- UI text is plain English. All user and window text is escaped with `esc()`. Colours use existing tokens in `static/style.css`; controls are keyboard-usable and labelled.
- LF line endings. Commit after each task, ending with the attribution trailer the session specifies.

## Review Focus

1. **A setting is fixed by an environment variable:** the screen shows it as locked with the reason, and does not pretend to save. (Task 6)
2. **A project folder's drive is unplugged:** the folder stays in Settings with a "missing" warning, tracking continues, and other folders still work. (Task 4)
3. **Window titles contain HTML, quotes, `%` or emoji:** they display literally and rules match them literally. (Tasks 9, 13)
4. **A correction is sent for entries that no longer exist or belong to another day:** the whole request is refused and nothing is half-saved. (Task 8)
5. **Save or Start tracking is pressed twice:** one correction, one rule, one tracker start. (Tasks 7, 12)

## File Map

| File | Responsibility |
|---|---|
| `settings.py` (new) | Read, validate, save settings; listeners |
| `tools/import_settings.py` (new) | One-time move of an existing install's values |
| `tools/compare_days.py` (new) | Dump day totals from any checkout, for the unchanged-totals check |
| `rules.py` (new) | Tables and storage for corrections, rules and review ticks |
| `effective.py` (new) | Apply corrections and rules to a day |
| `review.py` (new) | Blocks, rule suggestions, match counts |
| `api_review.py`, `api_settings.py` (new) | Flask blueprints; keeps `server.py` from growing |
| `static/settings.js`, `static/review.js` (new) | The new screens; `app.js` only gains tab hooks |

---

# Stage 1: Settings

### Task 1: Isolated data folder and port

**Files:** Modify `config.py`, `tests/conftest.py`, `serve.py`. Test: `tests/test_harness.py`.

**Interfaces:**
- Produces: `AI_TODO_DATA_DIR` (path) and `AI_TODO_PORT` (int) environment overrides for `config.DATA_DIR` and `config.PORT`. `DB_PATH`, `REPORTS_DIR` and the log follow `DATA_DIR`.
- Produces: an autouse fixture giving every test its own `database.DB_PATH` under `tmp_path`.

- [ ] **Step 1: Create the branch.** `git -C D:/Worktrees/dat-dev switch -c feat/setup-review feat/tracker-accuracy`. Copy the spec and this plan into the worktree and commit them as `docs: spec and plan for setup, settings, review and rules`.
- [ ] **Step 2: Failing test**

```python
def test_tests_never_use_the_live_data_folder():
    repo = Path(config.__file__).resolve().parent
    assert repo not in Path(config.DATA_DIR).resolve().parents
    assert Path(applog.LOG_PATH).parent == Path(config.DATA_DIR)
```

- [ ] **Step 3:** Run it. Expected: FAIL.
- [ ] **Step 4: Implement.** `conftest.py` sets `AI_TODO_DATA_DIR` to a temp folder at import time, before `config` can load, then adds the autouse fixture. `serve.py` also calls `watcher.start_watching()` before the tracker, as `app.py` does, so previews exercise project folders.
- [ ] **Step 5:** Run the full suite. Expected: 217 pass, and no `data/` folder is created or changed in the worktree by the run.
- [ ] **Step 6:** Commit `test: keep test runs out of the live data folder`.

### Task 2: Settings store

**Files:** Create `settings.py`; modify `database.py` (`init_db`). Test: `tests/test_settings.py`.

**Interfaces, produces:**
- Table `settings(key TEXT PRIMARY KEY, value TEXT)`, JSON values.
- `DEFAULTS: dict`, exactly the table in §5.1.
- `get(key) -> Any`: environment, then saved, then default. Returns the default if the table is missing or the value is unreadable or invalid, logging once per key.
- `set(key, value) -> Any`: validates, saves, notifies; raises `SettingError(message)` with user-readable text.
- `is_saved(key) -> bool`, `env_name(key) -> str | None` (the variable currently overriding it).
- `subscribe(key, callback)`: `callback(new_value)`; a raising callback is logged, not propagated.
- `reset_cache()`, `track_from() -> datetime.time | None`, `report_time() -> datetime.time`, `idle_seconds() -> int`.

Environment names: `AI_TODO_WORK_START`, `AI_TODO_REPORT_TIME`, `AI_TODO_IDLE_THRESHOLD` (**seconds**, unlike the saved minutes), `LM_STUDIO_URL`, `LM_STUDIO_MODEL`.

- [ ] **Step 1: Failing tests**

```python
def test_default_then_saved_then_env(monkeypatch):
    assert settings.get("track_from") == "09:00"
    settings.set("track_from", "10:30")
    assert settings.get("track_from") == "10:30"
    monkeypatch.setenv("AI_TODO_WORK_START", "07:00")
    assert settings.get("track_from") == "07:00"
    assert settings.env_name("track_from") == "AI_TODO_WORK_START"

def test_all_day_is_none():
    settings.set("track_from", None)
    assert settings.track_from() is None

@pytest.mark.parametrize("key,bad", [
    ("track_from", "25:00"), ("report_time", None), ("report_time", "6pm"),
    ("idle_minutes", 0), ("idle_minutes", 61), ("idle_minutes", True),
    ("ai_url", "file:///x"), ("ai_url", ""), ("nope", 1)])
def test_bad_values_are_refused_and_nothing_changes(key, bad):
    before = settings.DEFAULTS.get(key)
    with pytest.raises(settings.SettingError):
        settings.set(key, bad)
    assert not settings.is_saved(key)

def test_corrupt_saved_value_falls_back(): ...   # write '{oops' directly; get("idle_minutes") == 3
def test_missing_table_falls_back(): ...          # no init_db; get("report_time") == "18:00"
def test_idle_env_is_seconds(monkeypatch):
    monkeypatch.setenv("AI_TODO_IDLE_THRESHOLD", "90")
    assert settings.idle_seconds() == 90
def test_listener_gets_value_and_a_bad_one_is_contained(): ...  # two subscribers, first raises, second still called
```

- [ ] **Step 2:** Run. Expected: FAIL, no module `settings`.
- [ ] **Step 3: Implement.** Hold saved values in one lock-protected in-memory dict loaded on first use, because the tracker reads settings every 5 seconds. The autouse fixture from Task 1 calls `reset_cache()`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: settings store`.

### Task 3: Read settings live

**Files:** Modify `tracker.py`, `scheduler.py`, `summarizer.py`, `llm.py`, `classifier.py`, `server.py` (`/api/status`), `config.py`. Test: `tests/test_live_settings.py`.

**Interfaces:**
- Consumes: Task 2.
- Produces: `scheduler.upgrade_pending_reports()` honours `ai_enabled` and `ai_enabled_since`; `llm.test_connection(url=None) -> {"ok": bool, "models": [str], "message": str}`; `/api/status` gains `ai_wanted` (the setting), `ai_enabled` stays "wanted and online".

- [ ] **Step 1: Failing tests** (names and assertions)
  - `test_new_start_time_applies_on_next_tick`: a tracker with `track_from` one hour ahead records nothing; after `settings.set("track_from", None)` the next `_tick()` opens a session.
  - `test_idle_minutes_applies_live`: with `_idle_seconds` at 240, default 3 gives an idle session; after setting 5, the app session opens.
  - `test_ai_off_never_calls_the_model`: `llm.chat` patched to raise; `generate_report(day)` returns engine `rule-based`.
  - `test_ai_on_upgrades_only_from_enabled_day`: simple reports on 12-01 and 12-10, `ai_enabled_since="2026-12-05"`; only 12-10 is upgraded.
  - `test_turning_ai_on_records_the_day`: `settings.set("ai_enabled", True)` sets `ai_enabled_since` to today; setting it True again later does not move it.
  - `test_ai_url_change_clears_model_cache`: after a URL change, the next `_loaded_ids()` asks the new address.
  - `test_extra_game_folder_is_leisure`: with `extra_game_folders=[r"E:\MyGames"]`, `E:\MyGames\x\y.exe` is Leisure and `E:\MyGamesWork\y.exe` is Other.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** Replace the startup imports of `WORK_START`, `IDLE_THRESHOLD`, `REPORT_TIME`, `LM_STUDIO_URL`, `LM_STUDIO_MODEL`, `EXTRA_LEISURE_EXES` with calls at the point of use, then delete those constants from `config.py`. Update `test_leisure.py` to set the drive-based game folders through settings.
- [ ] **Step 4:** Run the full suite. Expected: PASS.
- [ ] **Step 5:** Commit `feat: apply tracking, report and AI settings without a restart`.

### Task 4: Project folders from settings

**Files:** Modify `projects.py`, `watcher.py`, `config.py`. Test: `tests/test_projects.py`, `tests/test_watcher_thread.py`, `tests/test_watcher_filter.py`.

**Interfaces, produces:**
- A root is `{"path": str, "kind": "children" | "single"}`. Functions also accept plain strings, meaning `children`, so existing tests hold.
- `projects.resolve(path, roots=None)` and `active_roots(roots=None)` default to settings (`project_roots`, `ignored_folders`).
- `projects.validate_root(path) -> str`: the normalised path, or raises `SettingError`.
- `projects.describe_roots() -> [{"path", "kind", "missing": bool, "projects": [str]}]`, at most 12 names each.
- `watcher.restart() -> bool`; subscribed to `project_roots` and `ignored_folders`.

- [ ] **Step 1: Failing tests**

```python
def test_single_root_is_the_project():
    roots = [{"path": r"D:\Thesis", "kind": "single"}]
    assert projects.resolve(r"D:\Thesis\ch1.docx", roots).project == "Thesis"
    assert projects.resolve(r"D:\Thesis\figs\a.png", roots).project == "Thesis"
    assert projects.resolve(r"D:\Thesis", roots) is None

def test_longest_root_wins_across_kinds():
    roots = [{"path": r"D:\Work", "kind": "children"},
             {"path": r"D:\Work\Acme\Site", "kind": "single"}]
    assert projects.resolve(r"D:\Work\Acme\Site\a.psd", roots).project == "Site"
    assert projects.resolve(r"D:\Work\Acme\b.psd", roots).project == "Acme"
```

  Also: `test_refused_roots` (parametrised over `C:\`, `%WINDIR%`, `%ProgramFiles%`, `%ProgramFiles(x86)%`, `%APPDATA%`, `%LOCALAPPDATA%`, a folder inside each, the user profile folder itself, `relative\path`, and a non-existent path); `test_documents_subfolder_is_allowed`; `test_missing_saved_root_is_kept_and_reported` (delete the folder after saving: still in settings, `missing` true, the other root still watched); `test_restart_watches_the_new_root_only` (a write in the new root is seen, a write in the removed one is not); `test_restart_failure_leaves_tracking_alive` (returns False, `latest_between` returns None).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** Delete `PROJECT_ROOTS` and `NEVER_WATCH` from `config.py`. Validation applies when adding, never when loading, so an unplugged drive cannot erase a saved folder. Change the tests that read the deleted constants to pass their own roots. `test_no_configured_root_is_itself_filtered` becomes a check that a root named `Build` still records writes.
- [ ] **Step 4:** Run the full suite. Expected: PASS.
- [ ] **Step 5:** Commit `feat: project folders come from settings, with single-project folders`.

### Task 5: Move existing installs over

**Files:** Create `tools/import_settings.py`; modify `settings.py`, `app.py`, `serve.py`. Test: `tests/test_settings_adoption.py`.

**Interfaces, produces:**
- `settings.adopt_existing_install(today: str) -> bool`, called right after `init_db()`. If `activity` has rows and `settings` is empty, saves `setup_done=true`, `track_from="10:00"`, `report_time="18:30"` (the old defaults), `ai_enabled=true`, `ai_enabled_since=today`.
- CLI: `import_settings.py --db PATH [--root P]... [--ignore P]... [--game-folder P]... [--leisure-app EXE]... --track-from HH:MM --report-time HH:MM [--ai]`. Runs `init_db()` on that database first, so the table exists. Writes only keys not already saved, always sets `setup_done`, prints what it wrote. Paths come from the command line, so none enter the repository.

- [ ] **Step 1: Failing tests:** `test_new_install_is_not_adopted`; `test_existing_install_keeps_old_hours_and_ai`; `test_adoption_runs_once` (a later change to `track_from` survives a second call); `test_import_does_not_overwrite_saved_values`; `test_import_then_adopt_keeps_imported_values`.
- [ ] **Step 2:** Run (FAIL), implement, run the full suite (PASS).
- [ ] **Step 3:** Check for leftovers: `git grep -nE "BlenderProjects|EpicGame|D5 WorkSpace|Ideogram" -- "*.py" ":!tests"`. Expected: no output. Reword the comments in `classifier.py` and `watcher.py` that name them.
- [ ] **Step 4:** Commit `feat: carry existing installs over to saved settings`.

### Task 6: Settings screen

**Files:** Create `api_settings.py`, `static/settings.js`; modify `server.py` (register), `templates/index.html`, `static/app.js` (tab hook), `static/style.css`. Test: `tests/test_api_settings.py`.

**Interfaces, produces:**
- `GET /api/settings` → `{values, locked: {key: env_name}, roots: describe_roots(), autostart, ai_remote: bool}`.
- `POST /api/settings` `{key, value}` → same payload, or 400 `{error}`. Only keys that have a control in §4.2 are accepted; a locked key gives 409.
- `POST /api/settings/pick-folder` → `{path}` or `{path: null}` when cancelled.
- `POST /api/settings/test-ai` `{url}` → `llm.test_connection(url)`.
- JS: `loadSettings()`, and a reusable `renderFolderEditor(el, roots, onChange)` that Task 7 also uses.

- [ ] **Step 1: Failing API tests:** read; save; bad value 400 with the `SettingError` text; `test_env_locked_setting_is_refused` (409, value unchanged); `test_internal_keys_are_not_settable` (`setup_done`, `ai_enabled_since`); refused folder gives 400; a request with a LAN `Host` header gives 403; a cross-site `Origin` gives 403; `ai_remote` false for `localhost` and `127.0.0.1`, true for `192.168.1.5`.
- [ ] **Step 2:** Run (FAIL), implement the API, run (PASS). The folder window runs on its own thread with COM initialised, using `win32com.shell.shell.SHBrowseForFolder`, and only one can be open at a time.
- [ ] **Step 3: Build the tab** with the groups in §4.2 (Rules arrives in Task 13). Locked fields are disabled with "Set by the environment variable NAME". A failed save restores the old value and shows the message. The remote-AI warning reads: "Your activity text will be sent to this address."
- [ ] **Step 4: Check in the browser** on `:8766` with a temp data folder: every control saves and survives reload; add, change and remove a folder; the pasted-path fallback; Test connection with LM Studio off; keyboard only; 375 px width; no console errors.
- [ ] **Step 5:** Commit `feat: settings screen`.

**Stage 1 gate:** full suite passes; run the stage's import and adoption against a copy of the live database and confirm hours, folders and AI match the current install. Then deploy (see Deployment).

---

# Stage 2: Setup

### Task 7: First-launch setup

**Files:** Modify `tracker.py`, `scheduler.py`, `api_settings.py`, `server.py`, `templates/index.html`, `static/app.js`, `static/style.css`; create `static/setup.js`. Test: `tests/test_setup.py`.

**Interfaces, produces:**
- `POST /api/setup/finish` → saves `setup_done=true`; repeat calls succeed and change nothing.
- `/api/status` gains `setup_done` and `dev` (`AI_TODO_DEV=1`).
- `/api/test/*` returns 404 unless `dev`.

- [ ] **Step 1: Failing tests:** `test_nothing_recorded_before_setup` (ticks with an active window add no rows and `snapshot_open()` is None); `test_no_report_before_setup` (past report time, no report); `test_tracking_starts_after_finish`; `test_finish_twice_is_harmless`; `test_test_tools_hidden_by_default` and `test_test_tools_available_in_dev`.
- [ ] **Step 2:** Run (FAIL), implement, run the full suite (PASS). Other tracker tests get `setup_done=true` from the autouse fixture.
- [ ] **Step 3: Build the wizard** as a full-page overlay with the four steps, privacy text and buttons from §4.1. Each step saves through `/api/settings` on **Next**, so closing the page midway loses nothing. Skip setup leaves the remaining defaults. Finish disables its button while saving. "Run setup again" in Settings opens it with current values and does not pause tracking.
- [ ] **Step 4: Check in the browser** with a new empty data folder on `:8766`: full run, Skip on step 1, Back, reload midway, keyboard only, 375 px. Confirm `activity` has 0 rows before finishing and grows after.
- [ ] **Step 5:** Commit `feat: first-launch setup; nothing is recorded before consent`.

**Stage 2 gate:** clean folder to tracking with no file edited. Deploy.

---

# Stage 3: Review and rules

### Task 8: Store corrections and rules

**Files:** Create `rules.py`; modify `database.py` (`init_db` tables from §5.3, `clear_day`). Test: `tests/test_rules_store.py`.

**Interfaces, produces:**
- `clean_changes(d) -> dict`: only `project` (str or None), `category` (non-empty str), `is_work` (bool); text trimmed to 80 characters; empty raises `RuleError`.
- `add_correction(day, activity_ids, changes, now) -> int`; `undo_correction(id, now)`; `reset_entries(day, activity_ids)` removes them from every correction.
- `corrections_for(day) -> {activity_id: [changes, ...]}`, oldest first, not undone.
- `add_rule(conditions, changes, from_day, now) -> int`, conditions being `app`, `title_contains`, `site`, `detected_project`; at least one non-blank.
- `replace_rule(id, conditions, changes, now) -> int`: removes the old rule and adds a new one with the same `from_day`, in one transaction.
- `stop_rule(id, today, now)` sets `until_day`; `remove_rule(id, now)` sets `removed_ts`.
- `active_rules() -> [dict]`, `all_rules() -> [dict]`.
- `save_correction_with_rule(day, ids, changes, conditions | None, from_day, now) -> (correction_id, rule_id | None)`, one transaction; `undo_both(correction_id, rule_id, now)`.
- `set_reviewed(day, on, now)`, `reviewed_ts(day)`.

- [ ] **Step 1: Failing tests:** `test_activity_rows_never_change` (table dump equal before and after every operation); `test_ids_from_another_day_refused_whole` (one good id and one foreign id: `RuleError`, 0 rows in both tables); `test_missing_id_refused`; `test_correcting_and_rule_is_all_or_nothing` (invalid rule leaves no correction); `test_no_project_is_kept_distinct_from_unchanged` (`{"project": None}` round-trips with the key present); `test_rule_needs_a_condition` (blank strings do not count); `test_replace_keeps_from_day`; `test_clear_day_removes_corrections_and_tick_but_not_rules`.
- [ ] **Step 2:** Run (FAIL), implement, run (PASS).
- [ ] **Step 3:** Commit `feat: store corrections and rules beside the recording`.

### Task 9: The corrected day

**Files:** Create `effective.py`; modify `classifier.py` (receives `NON_WORK_CATEGORIES` and `is_work_category(category)` from `summarizer.py`, which re-exports them). Test: `tests/test_effective.py`.

**Interfaces, produces:**
- `day_rows(day) -> [dict]`: activity rows with corrected `project`, `category`, `is_idle`, plus `is_work: bool`, `origin: {"project"|"category"|"is_work": "detected"|"rule"|"correction"}`, `rule_id`, and `detected: {"project", "category"}`. When the project's origin is not detected, `source` is that origin.
- `apply(rows, corrections, rules, day) -> [dict]`: pure; `day_rows` wraps it.
- `live_row(live, day) -> dict`: rules only.
- `matches(rule, row, day) -> bool`; `winning_rule(row, rules, day) -> dict | None`.
- `has_real_project(row) -> bool`: true when origin is rule or correction, `source` is `path`, `carry` or `research`, or the detected category is in `AUTHORING_CATEGORIES` and a project is set.
- `changed_since(day, ts) -> bool`.

- [ ] **Step 1: Failing tests**

```python
def test_correction_beats_rule_beats_detected(): ...
    # rule → project "R", category "Design"; correction → project "C"
    # result: project "C", category "Design"
def test_newer_correction_only_overrides_what_it_sets(): ...
    # 1st sets project "A", 2nd sets category "Admin" → both hold
def test_correction_can_clear_a_rules_project(): ...   # {"project": None} → None, origin "correction"
def test_most_conditions_wins_then_newest(): ...
def test_rules_do_not_trigger_each_other(): ...        # rule 1 sets project "X"; rule 2 needs detected_project "X" → not applied
def test_rule_dates(): ...                             # from 12-10, until 12-20: 12-09 no, 12-10 yes, 12-19 yes, 12-20 no
def test_changed_category_decides_work_unless_set(): ...  # Leisure → "Design": True; with is_work False: False
def test_away_marked_as_work_becomes_active(): ...     # is_idle 0; project alone leaves it idle
def test_rules_never_touch_away(): ...
@pytest.mark.parametrize("text", ["100% done", "<b>Hi</b>", "O'Neil \"x\"", "🌴 pics", "a_b"])
def test_title_text_is_matched_literally(text): ...    # matches itself, not "a-b" style near misses
def test_failure_returns_detected_values(monkeypatch): ...  # apply raises → raw rows with is_work and origin filled
def test_changed_since(): ...  # correction, undo, new, stopped and removed rule count only if they touch that day
```

- [ ] **Step 2:** Run (FAIL), implement, run (PASS). Matching is Python `casefold()`; no SQL `LIKE` and no regular expressions.
- [ ] **Step 3:** Commit `feat: apply corrections and rules when a day is read`.

### Task 10: Use the corrected day everywhere

**Files:** Modify `summarizer.py`, `server.py`; create `tools/compare_days.py`. Test: `tests/test_effective_reports.py`, existing summariser tests.

**Interfaces:**
- Consumes: `effective.day_rows`, `effective.live_row`.
- Produces: `_aggregate()["by_proj"]`, `proj_titles` and `proj_count` keyed `(app, subject, category, is_work)`. `_report_payload` gains `changed_since_report: bool`.
- `compare_days.py --repo PATH --db COPY --out FILE`: loads that checkout's `summarizer`, and writes per day: total, idle, by_app, by_cat, by_proj with keys cut to the first three parts, and work seconds.

- [ ] **Step 1: Failing tests:** a corrected project appears in the totals, AI context, simple report and markdown; an entry marked not work leaves the context and Projects list but stays in active time; an Away entry marked as work moves from idle to total; a Research entry with a corrected project reads "PROJECT — research", and clearing it gives "Learning: …"; `changed_since_report` turns true after a correction and false after regenerating.
- [ ] **Step 2:** Run (FAIL), implement, run the full suite (PASS). Replace every `get_activity` used for display and every `_is_work(category)` call; `git grep -n "_is_work(\|get_activity(" -- "*.py" ":!tests"` must then show only `database.py`, `effective.py` and the Test tools.
- [ ] **Step 3: Unchanged-totals check.** Copy the newest file in the live `data/backups/` to the scratch folder. Run `compare_days.py` against the live checkout and the worktree, each on its own copy, and compare the outputs. Expected: identical for every day. Any difference blocks the task.
- [ ] **Step 4:** Commit `feat: Today, Reports and the AI read the corrected day`.

### Task 11: Blocks and suggestions

**Files:** Create `review.py`. Test: `tests/test_review.py`.

**Interfaces, produces:**
- `blocks(rows) -> {"blocks": [...], "quick": {"seconds", "entries"}, "attention": int}`. A block: `{"ids", "app", "project", "category", "is_work", "is_idle", "start_ts", "end_ts", "seconds", "entries", "origin", "rule_id", "attention"}`.
- `suggest(row) -> dict` of conditions per §5.6.
- `count_matches(conditions, today, days=30) -> int`.
- `project_names() -> [str]`, `category_names() -> [str]`: distinct, most recent first, real projects only.
- Constants: `JOIN_GAP = 900`, `MIN_BLOCK = 120`, `ATTENTION = 600`.

Algorithm: walk entries by start time. Key is `("p", project, category, is_work)` if `has_real_project(row)`, else `("a", app, category, is_work)`; Away entries have their own key. Join the latest block with the same key if `start_ts - block.end_ts <= JOIN_GAP`, else open one. Blocks under `MIN_BLOCK` go to `quick`.

- [ ] **Step 1: Failing tests:** `test_seconds_always_add_up` (200 random entries, fixed seed: blocks plus quick equals the sum); `test_interleaved_apps_make_two_overlapping_blocks`; `test_join_gap_boundary` (900 joins, 901 does not); `test_browser_page_label_is_not_a_project`; `test_attention_rules` (10 min work with no project yes; leisure no; Away no; 9 min 59 s no); `test_away_is_separate`; `test_empty_day`; one `suggest` test per row of the §5.6 table; `count_matches` ignores Away and entries older than 30 days.
- [ ] **Step 2:** Run (FAIL), implement, run (PASS).
- [ ] **Step 3:** Run `blocks` over the database copy for days with more than 2 active hours and record the median and 90th percentile in the commit message. If the median is over 30, stop and raise it: the design promised a short list.
- [ ] **Step 4:** Commit `feat: group a day into review blocks`.

### Task 12: Review and rules API

**Files:** Create `api_review.py`; modify `server.py` (register). Test: `tests/test_api_review.py`.

**Interfaces, produces:**

| Endpoint | Body | Returns |
|---|---|---|
| `GET /api/review/<day>` | | `{day, blocks, quick, attention, reviewed, live, projects, categories}`; entry detail included per block |
| `POST /api/review/<day>/correct` | `{ids, changes, rule?: {conditions, scope: "today" \| "all"}}` | review payload plus `{correction_id, rule_id}` |
| `POST /api/review/<day>/reset` | `{ids}` | review payload |
| `POST /api/review/undo` | `{correction_id, rule_id?, day}` | review payload |
| `POST /api/review/<day>/reviewed` | `{on}` | `{reviewed}` |
| `POST /api/rules/preview` | `{conditions}` | `{matches}` |
| `GET /api/rules` | | `{rules}`, active ones, each with a `text` sentence |
| `POST /api/rules/<id>` | `{conditions, changes}` | `{rules}` |
| `POST /api/rules/<id>/remove` | `{mode: "stop" \| "everywhere"}` | `{rules}` |

- [ ] **Step 1: Failing tests:** each endpoint's happy path; invalid day 400 (not silently today); bad ids or changes 400 with nothing saved; `test_scope_today_starts_today_even_when_correcting_an_old_day`; `test_same_save_twice_makes_one_rule` (identical active conditions and changes reuse the rule); undo reverses both; LAN host and cross-site requests refused.
- [ ] **Step 2:** Run (FAIL), implement, run the full suite (PASS).
- [ ] **Step 3:** Commit `feat: review and rules API`.

### Task 13: Review and rules screens

**Files:** Create `static/review.js`; modify `static/settings.js`, `static/app.js`, `templates/index.html`, `static/style.css`.

**Interfaces:** Consumes Task 12. Produces `loadReview(day)`.

- [ ] **Step 1: Review tab** (between Today and Reports) as §4.3: date navigation, attention count, blocks, expandable entries, Quick switches, live entry marked "in progress", reviewed tick. Empty day text: "Nothing recorded on this day."
- [ ] **Step 2: Edit panel:** project and category with suggestions and free typing, a "No project" choice, and Counts as work. Only fields the user changed are sent. After saving, the "Do this every time?" step uses the suggested condition, editable, with a live match count, and the three buttons from §4.3. Buttons are disabled while saving. A toast offers **Undo**.
- [ ] **Step 3:** Corrected blocks show "Corrected" and **Reset to original**. Blocks set by a rule show "Set by a rule" linking to it, since resetting does not remove a rule.
- [ ] **Step 4: Rules list** in Settings as §4.4, with edit and the two remove choices.
- [ ] **Step 5: Report notice** from §4.5, reusing the existing overwrite question for hand-edited reports.
- [ ] **Step 6: Check in the browser** on `:8766` with a database copy: correct a block and a single entry; each of the three rule choices; undo; reset; both removals; Away marked as work; a title containing `<img src=x onerror=alert(1)>` shows as text; double-click on Save makes one correction; keyboard only; 375 px; no console errors. Today and Reports totals follow each change.
- [ ] **Step 7:** Commit `feat: review screen, rules list and report notice`.

### Task 14: Documentation and final check

**Files:** Modify `README.md`; remove finished items from `SESSION_HANDOFF.md` only if the user wants it tracked.

- [ ] **Step 1:** Update README: setup, settings, review, rules, `AI_TODO_DATA_DIR`, `AI_TODO_PORT`, `AI_TODO_DEV`. Remove instructions to edit `config.py`, and correct the defaults (09:00, 18:00, AI off until chosen).
- [ ] **Step 2:** Full suite; repeat Task 10's unchanged-totals check on a fresh copy; walk goals 1–5 of the spec and record the evidence for each.
- [ ] **Step 3:** Commit `docs: setup, settings and review`.

---

## Deployment (after each stage, with the user's go-ahead)

1. Tell the user the app needs a short restart, and ask them to quit it from the tray.
2. In the live checkout, delete the untracked copies of this spec and plan only after confirming they match the committed ones, since they would block the merge.
3. `git merge --ff-only feat/setup-review`.
4. Stage 1 only: before starting the app, back up `data/activity.db`, then run `tools/import_settings.py` with the current install's folders, ignored folders, game folders, 10:00, 18:30 and `--ai`. Take the values from `git show 46e73e3:config.py` and `46e73e3:classifier.py`.
5. The user starts the app. Confirm the log shows the expected folders being watched and new rows arriving.

Merging to `main` and pushing need a separate yes.

**Going back:** check out the previous commit and restart. Older code ignores the new tables, and still has its own values in `config.py`.
