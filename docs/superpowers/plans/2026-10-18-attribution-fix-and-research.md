# Attribution Fix and Research Time Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Credit file writes only to apps that create files, stop caches and logs counting as work, classify browser pages into research / leisure / channel / AI-assistant, link research to the project it was for, and keep entertainment out of work totals.

**Architecture:** The watcher gains two more filter rules. `_resolve_project` refuses any watcher hit for a session whose category is not in `AUTHORING_CATEGORIES`. A new pure module `research.py` classifies a browser page from its title and URL. The tracker sets the session's category from that classification, and at flush links research to the last folder-verified project within 15 minutes. The summariser re-keys its aggregate by `(app, subject, category)`, so rows from the same site with different categories stop overwriting each other.

**Tech Stack:** Python 3.13 (anaconda), SQLite, pywin32, pytest.

**Spec:** `docs/superpowers/specs/2026-10-18-attribution-fix-and-research-design.md`

## Global Constraints

- Work only in the worktree `D:\Worktrees\dat-dev`, branch `feat/studio-roadmap`. Never edit `D:\Script\Daily-Activity-Tracker`: the live app runs from there.
- Run tests with `C:/Users/lunay/anaconda3/python.exe -m pytest` from `D:\Worktrees\dat-dev`. Bare `python` has no pytest.
- LF line endings (`.gitattributes` sets `eol=lf`).
- Windows only. No new third-party dependency. No network access.
- Every word list and site list lives in `config.py` and is user-editable.
- A failure in page classification must never break tracking: the session falls back to category `Browser`.
- No test may touch the real `data/activity.db`: monkeypatch `database.DB_PATH` to a `tmp_path` first.
- No personal names in test fixtures. Use the YouTube titles in the spec's §6.3 table, which contain none.
- Historic rows are never rewritten.
- 96 tests pass at the start, and every task leaves the full suite green.

## Review Focus

1. **A title with emoji, Devanagari or curly quotes** (`🔴 LIVE: …`, `Prompts Aren’t Enough`) must classify without raising. *(Task 3)*
2. **`url` is `None`** (the UI Automation read failed, as on every `1Shows` row): classification uses the title only and never crashes on host rules. *(Task 3)*
3. **Classification raising inside the tracker** must leave a normally recorded `Browser` session, never a lost one. *(Task 5)*
4. **The live, unflushed session** is folded into the Today aggregate with the same 3-part key as flushed rows, so a research video being watched right now is not shown as work under the wrong category. *(Task 6)*
5. **Historic rows** (no `topic`, old categories such as `Other` for games) aggregate without error and keep their old meaning. *(Task 6)*

---

### Task 1: Caches and logs are never work

**Files:**
- Modify: `watcher.py` (`IGNORED_SEGMENTS`, `is_interesting`)
- Test: `tests/test_watcher_filter.py`

**Interfaces:**
- Produces: `watcher.is_interesting(path)`, signature unchanged.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run to verify they fail**

Run: `C:/Users/lunay/anaconda3/python.exe -m pytest tests/test_watcher_filter.py -v`
Expected: the first two tests FAIL; the third passes.

- [ ] **Step 3: Implement**

Add `"cache", "caches", "http_cache", "tmp", "temp"` to `IGNORED_SEGMENTS`. In `is_interesting`, after the suffix check, ignore a file whose case-folded stem (the name with its *last* extension removed) is `log`, or ends with `_log`, `-log` or `.log`. Comment why: running programs inside a root write logs under any extension, as QuantLab's `eod_log.txt` did.

- [ ] **Step 4: Run to verify they pass**

Run: `C:/Users/lunay/anaconda3/python.exe -m pytest tests/test_watcher_filter.py -v`, then the full suite.
Expected: all PASS, including the existing `test_no_configured_root_is_itself_filtered`.

- [ ] **Step 5: Commit** — `fix: ignore cache folders and log files written by running programs`

---

### Task 2: Only file-creating apps get credit

**Files:**
- Modify: `classifier.py` (`APP_MAP`; new `AUTHORING_CATEGORIES`)
- Modify: `tracker.py` (`_resolve_project`)
- Test: `tests/test_correlation.py`, `tests/test_leisure.py`

**Interfaces:**
- Produces: `classifier.AUTHORING_CATEGORIES: frozenset[str]` =
  `{"Coding", "3D / Modeling", "3D / Texturing", "3D / Photogrammetry", "Game Dev", "2D / Design", "Video / Motion", "Video / Editing", "Documents", "Notes"}`
- `Tracker._resolve_project(c, end_ts, roots=None) -> (project, path, source)`, signature unchanged.

- [ ] **Step 1: Write the failing tests**

In `tests/test_correlation.py`, extend the `_session` helper with a `category="3D / Modeling"` keyword parameter, then add:

```python
@pytest.mark.parametrize("category", ["Browser", "AI Assistant", "Other",
                                      "Leisure", "Communication", "Research"])
def test_a_write_during_a_non_authoring_session_is_not_credited(monkeypatch, category):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher(ts=now - 10,
        path=r"D:\BlenderProjects\Beetle Car\Blender\car.blend"))
    _session(t, start=now - 60, app="Firefox", project="YouTube", category=category)
    project, path, source = t._resolve_project(t._cur, now, roots=[r"D:\BlenderProjects"])
    assert (project, path) == ("YouTube", None)
    assert t._carry is None                      # and it never starts a carry

def test_a_write_during_a_coding_session_is_credited(monkeypatch):
    now = time.time()
    t = _tracker_with(monkeypatch, FakeWatcher(ts=now - 10,
        path=r"D:\Script\Expo-Tracker\app\main.py"))
    _session(t, start=now - 60, app="VS Code", project="main", category="Coding")
    project, _, source = t._resolve_project(t._cur, now, roots=[r"D:\Script"])
    assert (project, source) == ("Expo-Tracker", "path")
```

In `tests/test_leisure.py`:

```python
@pytest.mark.parametrize("exe,app,cat", [
    ("adobe premiere pro.exe", "Premiere Pro", "Video / Editing"),
    ("pureref.exe", "PureRef", "2D / Design"),
    ("realityscan.exe", "RealityScan", "3D / Photogrammetry"),
    ("appletv.exe", "Apple TV", "Leisure"),
    ("meldstudio.exe", "Meld Studio", "Recording"),
    ("lockapp.exe", "Lock screen", "System"),
])
def test_real_executables_seen_on_this_machine_are_mapped(exe, app, cat):
    a, c, _ = classifier.classify(exe, "x")
    assert (a, c) == (app, cat)

def test_authoring_categories_exclude_every_non_creating_category():
    for cat in ("Browser", "AI Assistant", "Communication", "Music", "System",
                "Leisure", "Recording", "Research", "YouTube Channel", "Other"):
        assert cat not in classifier.AUTHORING_CATEGORIES
```

- [ ] **Step 2: Run to verify they fail**

Run: `C:/Users/lunay/anaconda3/python.exe -m pytest tests/test_correlation.py tests/test_leisure.py -v`
Expected: FAIL. Non-authoring writes are credited, and the new executables are unmapped.

- [ ] **Step 3: Implement**

- Add the `APP_MAP` entries exactly as in the test. `shellexperiencehost.exe` and `searchhost.exe` map to `("Windows Shell", "System")`.
- Define `AUTHORING_CATEGORIES`.
- In `_resolve_project`, accept a watcher hit, and allow the carry branch to return, only when `c["category"] in AUTHORING_CATEGORIES`. Otherwise fall through to the title branch.

- [ ] **Step 4: Run to verify they pass** — targeted files, then the full suite. Expected: all PASS.

- [ ] **Step 5: Commit** — `fix: credit file writes only to apps that create files`

---

### Task 3: Classify browser pages

**Files:**
- Create: `research.py`
- Modify: `config.py` (new lists, after `EXTRA_LEISURE_EXES`)
- Test: `tests/test_research.py`

**Interfaces:**
- Consumes: `classifier._strip_browser_suffix(title)`, `browser_url.domain_of(url)`.
- Produces:
  - `research.classify_page(title: str | None, url: str | None) -> tuple[str | None, str | None]`. Returns `(kind, topic)`: kind is one of `"research"`, `"leisure"`, `"channel"`, `"assistant"`, or `None`; topic is a display name or `None`.
  - `research.CATEGORY_FOR_KIND = {"research": "Research", "leisure": "Leisure", "channel": "YouTube Channel", "assistant": "AI Assistant"}`
  - `config` names: `RESEARCH_STRONG_PHRASES`, `RESEARCH_LEISURE_PHRASES`, `RESEARCH_TOPICS` (an ordered list of `(display_name, [terms])`), `RESEARCH_DOCS_HOSTS`, `RESEARCH_DOCS_PREFIXES`, `AI_CHAT_HOSTS`, `STREAMING_HOSTS`, `STREAMING_TITLE_SITES`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest, research

@pytest.mark.parametrize("title,url,expected", [
    ("How to Make Your First Game in Unreal Engine 5 in 2026 - Full Beginner Course - YouTube — Mozilla Firefox",
     "https://www.youtube.com/watch?v=a", ("research", "Unreal Engine")),
    ("(7) 1-hour of Unreal GPU Optimization Tips & Tricks - YouTube", None, ("research", "Unreal Engine")),
    ("(15) Optimizing the Game Thread | Unreal Fest 2024 - YouTube", None, ("research", "Unreal Engine")),
    ("(64) Kafka Tutorial for Beginners | Everything you need to get started", None, ("research", "Programming")),
    ("(21) OpenAI Dev Day 2026: Everything Announced in 15 Minutes", None, ("research", "AI tools")),
    ("(7) The 7 Skills You Need to Build AI Agents", None, ("research", "AI tools")),
    ("Obsidian in 24 Minutes - YouTube", None, ("research", "Obsidian")),
    ("(11) 🔴 LIVE: Some Streamer | Black Myth: Wukong Gameplay | Epic Boss Fights", None, ("leisure", None)),
    ("(18) Quarantine Zone (FULL GAME PART 1)", None, ("leisure", None)),
    ("The Amazing Louvre Museum Abu Dhabi - Full Tour 4K", None, ("leisure", None)),
    ("Game of Thrones (2011-2019) - 1Shows — Mozilla Firefox", None, ("leisure", None)),
    ("SomeStreamer - Twitch — Mozilla Firefox", None, ("leisure", None)),
    ("Channel analytics - YouTube Studio", "https://studio.youtube.com/channel/x/analytics", ("channel", None)),
    ("ChatGPT", "https://chatgpt.com/c/123", ("assistant", None)),
    ("Claude", "https://claude.ai/chat/1", ("assistant", None)),
    ("Watch Something", "https://www.netflix.com/watch/1", ("leisure", None)),
    ("(83) Creating is hard until you do this.", None, (None, None)),
])
def test_real_titles(title, url, expected):
    assert research.classify_page(title, url) == expected

def test_strong_learning_beats_leisure():
    assert research.classify_page("Unreal Engine 5 gameplay programming tutorial", None) \
        == ("research", "Unreal Engine")

def test_leisure_beats_a_bare_topic():
    assert research.classify_page("Unreal Engine 5 Gameplay Trailer", None)[0] == "leisure"

def test_docs_site_without_topic_is_general_research():
    assert research.classify_page("Something", "https://docs.python.org/3/") == ("research", "General")

def test_github_is_not_a_docs_site():
    assert research.classify_page("someone/some-repo", "https://github.com/someone/some-repo") == (None, None)

def test_terms_match_whole_words_with_optional_plural():
    assert research.classify_page("Prompts Aren’t Enough: 4 Claude Skills", None) == ("research", "AI tools")
    assert research.classify_page("Upgrading the catalogue", None) == (None, None)   # "gpt"/"log" never match inside words

@pytest.mark.parametrize("title", [None, "", "   ", "🐒🔴", "हिंदी ट्यूटोरियल"])
def test_degenerate_titles_never_raise(title):
    research.classify_page(title, None)

def test_unparseable_url_falls_back_to_title():
    assert research.classify_page("Blender Tutorial", "not a url")[0] == "research"
```

- [ ] **Step 2: Run to verify they fail**

Run: `C:/Users/lunay/anaconda3/python.exe -m pytest tests/test_research.py -v`
Expected: FAIL with `ModuleNotFoundError: research`

- [ ] **Step 3: Add the config lists**

Seed them with the spec's §6.3 lists verbatim. `RESEARCH_TOPICS` order, which decides which topic wins when a title names several:

1. *Unreal Engine*
2. *Blender*
3. *Substance*
4. *ZBrush*
5. *Maya*
6. *Houdini*
7. *AI tools*
8. *Programming*
9. *3D / Real-time*
10. *Obsidian*

`RESEARCH_DOCS_PREFIXES = ("docs.", "learn.", "developer.")`. `STREAMING_TITLE_SITES` comes from the spec's "streaming site names in titles" list.

- [ ] **Step 4: Implement `classify_page`**

Rules apply in the spec's §6.3 order, first match wins:

1. channel host
2. AI-chat host
3. streaming host, or a streaming site as the last ` - ` title segment
4. strong learning phrase
5. leisure phrase
6. topic term, or docs host / prefix
7. otherwise `None`

The matching algorithm the signature does not determine:

- **Normalise.** Apply `_strip_browser_suffix`, then strip a trailing ` - YouTube` and a leading `(\d+) ` counter, then case-fold.
- **Alphanumeric terms.** Match each one as `(?<![a-z0-9])` + `re.escape(term)` + `s?(?![a-z0-9])`.
- **Other terms.** Terms containing anything other than letters, digits and spaces (`live:`, `🔴`, `disney+`) match as plain substrings.
- **"In N minutes".** Matched by `\bin \d+ minutes?\b`.
- **Hosts.** Use `browser_url.domain_of`. A host matches `h` when it equals `h` or ends with `"." + h`.
- **Topic.** The first `RESEARCH_TOPICS` entry with any term in the title. Research with no topic term gets `"General"`. Non-research kinds get `None`.
- **Never raise.** Wrap the body; on any exception return `(None, None)`.

- [ ] **Step 5: Run to verify they pass** — targeted file, then the full suite. Expected: all PASS.

- [ ] **Step 6: Commit** — `feat: classify browser pages as research, leisure, channel or AI chat`

---

### Task 4: Store the topic

**Files:**
- Modify: `database.py` (CREATE TABLE, migration block, `add_activity`)
- Test: `tests/test_migration.py`

**Interfaces:**
- Produces: `database.add_activity(day, app, title, category, project, start_ts, end_ts, is_idle, url=None, path=None, source=None, topic=None)`

- [ ] **Step 1: Write the failing tests**

```python
def test_topic_column_is_added_to_a_pre_change_table(tmp_path, monkeypatch):
    # Build the activity table exactly as it was before this change (with path
    # and source, without topic), insert a row with project "Old", then
    # migrate. Copy the shape of the existing
    # test_migration_adds_path_and_source_to_a_pre_branch_table, adding the
    # path and source columns to its hand-written CREATE TABLE.
    database.init_db()
    assert "topic" in _cols(str(db), "activity")
    row = database.get_activity("1999-01-01")[0]
    assert row["topic"] is None and row["project"] == "Old"

def test_add_activity_stores_topic(tmp_path, monkeypatch):
    ...
    database.add_activity("1999-01-02", "Firefox", "t", "Research", None,
                          1000.0, 1100.0, 0, source="learning", topic="Unreal Engine")
    row = database.get_activity("1999-01-02")[0]
    assert (row["source"], row["topic"]) == ("learning", "Unreal Engine")
```

Follow the existing pattern in `tests/test_migration.py`: `monkeypatch.setattr(database, "DB_PATH", str(db))` before any call.

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL, no `topic` column.
- [ ] **Step 3: Implement.** Add `topic TEXT` to CREATE TABLE after `source`, add a guarded `ALTER TABLE` in the migration block with a one-line comment, and widen `add_activity`.
- [ ] **Step 4: Run to verify they pass** — targeted file, then the full suite.
- [ ] **Step 5: Commit** — `feat: store a learning topic on activity rows`

---

### Task 5: Research in the tracker

**Files:**
- Modify: `tracker.py` (`__init__`, `_open`, `_tick` browser branch, new `_resolve_research`, `_flush`, `snapshot_open`)
- Modify: `config.py` — `RESEARCH_LINK_WINDOW = 900`, `RESEARCH_CHAIN_BREAK = 120` (seconds)
- Test: `tests/test_research_link.py`

**Interfaces:**
- Consumes: `research.classify_page`, `research.CATEGORY_FOR_KIND`, `classifier.AUTHORING_CATEGORIES`, `add_activity(..., topic=)`.
- Produces:
  - `Tracker._open(app, title, category, project, is_idle, url=None, topic=None)`, storing `"topic"` in the session dict.
  - `Tracker._anchor: tuple[str, float] | None`, holding `(project, end_ts)` of the last research anchor.
  - `Tracker._resolve_research(c: dict, end_ts: float) -> tuple[str | None, str, str | None]`, returning `(project, source, topic)`.
  - `snapshot_open()` additionally returns `"topic"`.

- [ ] **Step 1: Write the failing tests**

Drive `_flush` directly, like `tests/test_correlation.py` does. Build the tracker with `Tracker.__new__`, set `_cur`, `_carry`, `_anchor`, `_written`, monkeypatch `tracker.add_activity` with a capturing stub, and patch `tracker._time` with a fake clock. Write tests named and asserting:

- `test_research_within_15_minutes_of_a_saved_project_is_credited_to_it` — an authoring session flushes with `source="path"` and project `Beetle Car`, ending at t=0. A `Research` session starts at t=600. The captured row has `project="Beetle Car"`, `source="research"`, `topic` as classified.
- `test_research_after_15_minutes_becomes_learning` — the research session starts at t=901. The row has `project=None`, `source="learning"`, `topic="Unreal Engine"`.
- `test_a_run_of_tutorials_stays_on_the_project` — research 1 runs from t=600 to t=1400 and links. Research 2 starts at t=1450, more than 15 minutes after the save. It also links, because research 1 moved the anchor.
- `test_a_non_research_session_of_two_minutes_breaks_the_chain` — between the two research sessions, a `Communication` session lasts 120 s. Research 2 becomes learning.
- `test_a_short_non_research_blip_does_not_break_the_chain` — the same session at 119 s, and research 2 still links.
- `test_title_derived_projects_never_anchor_research` — an authoring session with `source="title"` is followed by research, which becomes learning.
- `test_youtube_studio_is_channel_work` — the category `YouTube Channel` gives `project="YouTube channel"`, `source="channel"`.
- `test_classification_failure_records_a_plain_browser_session` — monkeypatch `research.classify_page` to raise and run the browser branch of `_tick` with a faked `_foreground` and `browser_url.get_url_safe`. Exactly one session opens, with category `Browser`. *(Review Focus 3)*
- `test_every_browser_exe_is_classified` — parametrised over `classifier.BROWSER_EXES`: a page titled `"Blender Tutorial"` opens a `Research` session.

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL, since `_resolve_research` and `topic` don't exist yet.

- [ ] **Step 3: Implement**

- **`_tick` browser branch.** After the URL read, call `classify_page(title, url)` inside try/except. On a kind, set `category = CATEGORY_FOR_KIND[kind]`; if the kind is `"research"`, pass `topic` to `_open`. Leave `project` as `classify` set it (the site). On an exception, keep `Browser` and log once.
- **`_flush`:**
  - If `c["category"]` is `Research` or `YouTube Channel`, call `_resolve_research` and write `path=None`. Otherwise call `_resolve_project` as today.
  - Then update `_anchor`:
    - set it to `(project, end_ts)` when the session is authoring and the source is `path` or `carry`;
    - move its end to `end_ts` when a research session was linked;
    - clear it when the session is not idle, not `Research`, and lasts at least `RESEARCH_CHAIN_BREAK` seconds;
    - otherwise leave it alone.
- **`_resolve_research`** returns, in this precedence:
  - `("YouTube channel", "channel", None)` for channel sessions;
  - `(anchor_project, "research", c["topic"])` when `c["start"] - anchor_end <= RESEARCH_LINK_WINDOW`;
  - `(None, "learning", c["topic"])` otherwise.

- [ ] **Step 4: Run to verify they pass** — targeted file, then the full suite.
- [ ] **Step 5: Commit** — `feat: link research time to the project it was for`

---

### Task 6: Report and dashboard aggregation

**Files:**
- Modify: `summarizer.py` (`_aggregate`, `_is_work`, `_build_context`, `_rule_based_tasks`)
- Modify: `server.py` (the two `by_proj` consumers, near lines 188 and 334)
- Test: `tests/test_leisure.py` (update the hand-built aggregate), new `tests/test_summarizer_research.py`

**Interfaces:**
- Produces:
  - `_aggregate(day)`: `by_proj`, `proj_titles` and `proj_count` are keyed by `(app, subject, category)`, and `proj_cat` is removed.
  - The subject is the row's `project`. For learning rows (`source == "learning"`) it is `f"Learning: {topic}"`. When there is no project it is `"General"`.
  - `_is_work(category: str) -> bool` replaces `_is_work(agg, app, proj)`.

- [ ] **Step 1: Write the failing tests**

Monkeypatch `summarizer.get_activity` to return hand-built rows and `summarizer.tracker.live_session` to return `None`, or a live dict where stated:

- `test_leisure_and_plain_youtube_rows_do_not_overwrite_each_other` — two Firefox rows with project `YouTube`, one `Leisure` (600 s) and one `Browser` (300 s), become two keys. Only the `Browser` one counts as work.
- `test_learning_is_grouped_by_topic` — two learning rows with topic `Unreal Engine` (1200 s and 600 s) become one key `("Firefox", "Learning: Unreal Engine", "Research")` worth 1800.
- `test_live_research_session_uses_the_same_key` — the live session is a `Research` session with project `None` and topic `Blender`, so the key is `("Firefox", "Learning: Blender", "Research")`. *(Review Focus 4)*
- `test_historic_rows_without_topic_aggregate` — rows with no `topic` key, or a `None` topic, and category `Other` aggregate as before, with no exception. *(Review Focus 5)*
- `test_context_labels_linked_research_and_learning` — `_build_context` output contains `RESEARCH for this project` on a linked research line and `Learning: Unreal Engine` on a learning line.
- `test_rule_based_lists_learning_and_channel` — the `_rule_based_tasks` texts include `Learning: Unreal Engine`, `YouTube channel`, and `Beetle Car — research (2 videos/pages)`.

Update `tests/test_leisure.py::test_a_game_is_absent_from_work_done_but_present_in_the_breakdown` to the 3-part keys. It must still fail if `_is_work` returns `True`.

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.** Re-key `_aggregate` (including the live fold-in), switch every `_is_work` call to the category taken from the key, and update the context and rule-based wording as tested. In `server.py`, unpack `(a, p, cat)` and call `_is_work(cat)`.
- [ ] **Step 4: Run to verify they pass** — targeted files, then the full suite. Also run `C:/Users/lunay/anaconda3/python.exe -c "import server"`; expected: it imports cleanly.
- [ ] **Step 5: Commit** — `fix: aggregate by category so research, leisure and browsing stay apart`

---

### Task 7: An attribution check you can re-run

**Files:**
- Create: `tools/attribution_check.py`
- Test: `tests/test_attribution_check.py`

**Interfaces:**
- Produces:
  - `attribution_check.check(db_path: str, since: str) -> dict`, with keys:
    - `"non_authoring_credits"`: list of `(app, category, project, seconds)` for rows with `source` in `('path', 'carry')` whose category is not authoring;
    - `"noise_paths"`: list of paths matching `http_cache`, `\cache\` or a log-named stem;
    - `"browser_split"`: a `{category: seconds}` dict for browser apps.
  - A CLI, `python tools/attribution_check.py [--since YYYY-MM-DD]`, prints those sections. It opens the database read-only (`mode=ro` URI) and defaults to `data/activity.db`.

- [ ] **Step 1: Write the failing test** — build a tmp database with `init_db()`, then insert:
  1. one Firefox `path` row (a leftover misattribution);
  2. one `Coding` row with an `http_cache` path;
  3. one `Research`, one `Leisure` and one `Browser` Firefox row.

  Assert each key reports exactly those rows.

- [ ] **Step 2: Run to verify it fails.**
- [ ] **Step 3: Implement.** Plain SQL plus the same log-stem rule as Task 1; import it from `watcher` rather than duplicating it. Never write to the database.
- [ ] **Step 4: Run to verify it passes** — targeted file, then the full suite.
- [ ] **Step 5: Commit** — `feat: add a re-runnable attribution check`
