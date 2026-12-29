# Session handoff — Daily Activity Tracker

**Written:** 2026-10-19, at the end of a long session. Read this first in a new session.

---

## 1. Where things stand, in one paragraph

Phase 1 (path-based project detection) and **Project 1 of 7** (the attribution fix plus browser research time) are built, reviewed and **deployed to the branch the live app runs from**. The user has **not yet restarted the app**, so the running process is still on old code. Project 2 is next and has not been started: no design, no plan, no code. The user has handed all design calls to Claude ("go with whatever recommended settings suit the project best… execute"). Stop only for money, accounts, downloads, or merges to `main`.

---

## 2. Environment

| Thing | Value |
|---|---|
| Live checkout | `D:\Script\Daily-Activity-Tracker`, branch **`feat/tracker-accuracy`** @ `46e73e3`. The live app runs from here. |
| Dev worktree | `D:\Worktrees\dat-dev`, branch **`feat/studio-roadmap`** @ `46e73e3`. All new work happens here. |
| `main` | Has **not** had Phase 1 or Project 1 merged. Ask the user before merging to `main`. |
| Python | `C:\Users\lunay\anaconda3\python.exe` (and `pythonw.exe` for the app). Bare `python` is 3.14 with no dependencies and no pytest. |
| Tests | `C:/Users/lunay/anaconda3/python.exe -m pytest` from the repo root. **216 pass.** |
| Live app | Flask on `127.0.0.1:8765`, tray icon, started by `run.bat` or the Scheduled Task `DailyActivityTracker` (autostart on logon). |
| AI | LM Studio on `localhost:1234` (Gemma). All 73 stored reports were made by LM Studio. |
| Data | `data/activity.db` (SQLite, WAL), about 26,400 rows. `data/reports/*.md`. `data/tracker.log`. |
| Watched project roots | `D:\BlenderProjects`, `D:\Script` (in `config.PROJECT_ROOTS`) |
| Never watched | `D:\EpicGame`, `D:\Games`, `D:\GOG`, `D:\D5 WorkSpace`, `D:\Ideogram` (the Obsidian vault) |
| Obsidian vault | `D:\Ideogram\Ideogram` (empty apart from `Welcome.md`) |

**Why the worktree sits outside `D:\Script`:** `D:\Script` is a watched root. Edits made there would be recorded as work by the live app, and the live app would pick up half-finished code if it restarted mid-change.

**Deploying a finished project to the live app:** in `D:\Script\Daily-Activity-Tracker`, run `git merge --ff-only feat/studio-roadmap`, then run the suite and `python -c "import app, server, tracker"`. Then ask the user to **fully restart** the app: quit from the tray and relaunch. A browser refresh is not enough.

---

## 3. Working conventions (keep these)

- **Never disturb the live app on `:8765`.** If a preview server is needed, use a throwaway one on `:8766`. Tests use tmp databases; monkeypatch `database.DB_PATH` first.
- **Open the real database read-only only:** `sqlite3.connect("file:data/activity.db?mode=ro", uri=True)`.
- **After any Python change, tell the user to fully restart the app.**
- **Keep project and client names out of tracked source files.** Test fixtures use invented names or folder names already on disk.
- **`static/icons/gcal.png` is Google Calendar's real logo** (a trademark). It's flagged and not yet replaced.
- **LF line endings** (`.gitattributes` sets `eol=lf`).
- **`.superpowers/` is a git-ignored scratch workspace.** Never commit anything under it.
- **Commit trailer:** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Process used for each project:**
  1. Write a short design in `docs/superpowers/specs/`.
  2. Write a plan in `docs/superpowers/plans/`.
  3. Run subagent-driven development: one implementer per task, a reviewer after each, then a final whole-branch review on the most capable model and one fix wave.
  4. Keep a ledger at `<worktree>/.superpowers/sdd/<plan>/progress.md`. Record every decision as `Ruling: … — why — cost if wrong`, and list every ruling for the user at the end.
- **Talking to the user:** they want execution, not check-ins. Keep status lines short and say plainly what changed for them. They are a creative technologist in India who works in Blender, Unreal Engine and code.

---

## 4. Waiting on the user

1. **Restart the app.** Project 1 isn't live until then. The `topic` column migration runs on that restart; it was verified safe on a byte-identical copy of the database.
2. **Decide whether to install `uiautomation`.** The final review found that browser URLs have **never** been captured on this machine: 0 of 26,376 rows have a URL, because Anaconda's Python lacks the `uiautomation` package. Every URL-based rule silently falls back to the window title. Project 1 was made to work from titles alone, so nothing breaks either way. Installing would mean running `C:\Users\lunay\anaconda3\python.exe -m pip install uiautomation` (about 1 MB from PyPI). It's a download, so **ask before running it.**
3. **After a day of real use, run the attribution check** with the restart date. Older rows keep their old values, so an earlier date mixes in pre-fix data.
   ```
   C:\Users\lunay\anaconda3\python.exe tools\attribution_check.py --since <restart-date>
   ```
   Targets:
   - no `path`/`carry` credits on Browser, AI Assistant, chat, video, game or `Other` apps;
   - no cache or log paths;
   - browser time split into Research, Leisure, YouTube Channel, AI Assistant and Browser;
   - VS Code and Blender saves credited.

---

## 5. What has been built

### Phase 1 — project detection from real file paths (spec 2026-10-04, plan 2026-10-11)
- `projects.py` resolves a path to a project: `<Root>\<Project>\…`.
- `watcher.py` runs one thread per root on `ReadDirectoryChangesW`. Shutdown uses `CancelIoEx`, start waits until the watches are ready, events are stamped with the file's mtime (clamped), and there's a noise filter.
- Correlation happens at flush in `tracker.py`: a "carry" lets an app inherit its last path-derived project across window-title changes.
- `activity.path` and `activity.source` columns. `source` is `path`, `carry`, `title`, `research`, `learning` or `channel`.
- A `Leisure` category for games, excluded from work totals.

### Project 1 — attribution fix and research time (spec and plan 2026-10-18)
- **Only file-creating apps can claim a file save:** `classifier.AUTHORING_CATEGORIES`. Browsers, the Claude app, games, video players and unknown apps cannot.
- **Caches and logs are ignored:** `cache`, `http_cache`, `tmp` and `temp` folders, `*_log.*` names, atomic-write temp files, and `sedXXXXXX` files.
- **The folder check is root-relative**, so folders above a root never veto a write.
- **The carry** survives a quick browser or video detour, and expires 15 min after that app's last path/carry session (`CARRY_EXPIRY = 900`).
- **`research.py`**: `classify_page(title, url)` returns `research`, `leisure`, `channel`, `assistant` or `None`.
  - It works from titles alone because there are no URLs.
  - Bare tool words count as research only on YouTube and Google Search titles.
  - Title fallbacks cover ChatGPT, Claude, Gemini, YouTube Studio, Apple TV, 1Tube, 1Shows, Twitch and Kick.
  - All word lists are editable in `config.py`.
- **Research linking:** research is credited to the last folder-verified project if it started within 15 min of that project's session (`RESEARCH_LINK_WINDOW = 900`).
  - A run of tutorials extends the window.
  - Any non-research session of 2 min or more breaks the chain (`RESEARCH_CHAIN_BREAK = 120`).
  - Otherwise the row is stored as `learning` with a `topic` (new `activity.topic` column).
- **The summariser is keyed by `(app, subject, category)`**, so Leisure, Research and plain browsing stay separate. Report lines include *Learning: Unreal Engine*, *Beetle Car — research (2 videos/pages)* and *YouTube channel*.
- **App-table fixes:**
  - Premiere Pro's real executable now matches; it had been `Other`.
  - PureRef, RealityScan, Affinity, Notepad and Notepad++ are file-creating apps.
  - Apple TV, Party Animals and VLC are Leisure.
  - The Windows lock screen and shell are System.
- **`tools/attribution_check.py`** is a read-only check of attribution quality with five sections.

**Real-data effect, replayed over history:**
- 100% of the old false credits are removed. The worst was 77 min of *Batman: Arkham Knight* credited to Expo-Tracker, because Expo-Tracker's cache was writing in the background.
- Browser time would split into 821 min research, 1,930 min leisure, 370 min AI chat, 75 min channel work and the rest plain browsing.

---

## 6. The roadmap (from the market research)

Order agreed with the user. The Blender in-app plugin is **excluded**: the user will decide later how to approach it.

| # | Project | Status | Notes |
|---|---|---|---|
| 1 | Attribution fix + research time | **Done, deployed, awaiting restart** | see §5 |
| 2 | Reports without AI; renders **and hands-off video watching** count as work | **Next — not started** | see below |
| 3 | Shot / asset attribution from folder names | Not started | Moved before timesheets because timesheets and Kitsu need it |
| 4 | Clients, billable flag, CSV export, review-and-submit timesheet | Not started | The team layer, and the main thing to sell |
| 5 | Kitsu connector, then Harvest / Toggl | Not started | **Needs the user's API tokens** to test against live services |
| 6 | "Ask your week" local chat | Not started | Local LLM through LM Studio |
| 7 | Signed installer, no Python dependency, auto-update | Not started, last on purpose | **Needs approval for downloads and a code-signing decision** |

### Project 2 — notes already gathered
- **"Reports without AI" is partly done already.** `summarizer.generate_report` falls back to `_rule_based_tasks` when LM Studio fails. Before designing, check `scheduler.py`: is the 6:30 PM report ever skipped, and does the `ai_only` upgrade pass work? The real gap is likely the *quality* of the rule-based report (project totals, learning topics, a clear "AI unavailable" note), and that `LM_STUDIO_TIMEOUT` is 180 s.
- **Renders count as work.** When the user goes idle (no input for `IDLE_THRESHOLD` = 180 s) but a render is running, record the time as a distinct `Rendering` category rather than idle. The planned call is to detect sustained CPU (psutil) or GPU (`win32pdh` "GPU Engine" per-pid counters, pywin32 already present) use by a known render-capable app (Blender, Unreal, D5, Marmoset, Premiere, After Effects, Media Encoder, DaVinci). Stop after about 60 s below threshold. Keep it a separate category so it stays visible.
- **Hands-off video watching** (moved here from Project 1). `GetLastInputInfo` ignores playback, so a tutorial watched without touching the mouse becomes idle after 3 min. That undercounts research by about 10–15% and can turn the second half of a tutorial into *Learning* instead of linked research. Proposed fix: when the foreground browser has a *playing* media session (the app already reads SMTC via `winsdk` in `nowplaying.py`), hold off idle.

### Calls already made for later projects (not yet written into a design)
- **Project 3:**
  - The item is a shot code (`SH010`, `SQ01_SH010`, `ep01_sq02_sh030`), or `assets/<type>/<name>`, or the stem of a DCC document (`.blend`, `.ma`/`.mb`, `.max`, `.hip`, `.uproject`/`.umap`, `.psd`, `.spp`, `.ztl`, `.aep`, `.prproj`). Code-file stems are not used.
  - It is stored in a new `item` column.
- **Project 4:**
  - Timesheets go to a **shared folder**, Memtime-style: the artist reviews the day, then submits JSON/CSV into any synced folder.
  - A manager "Team" tab reads that folder: per person, per project and per client totals, approve and lock, CSV export.
  - Raw activity never leaves the artist's machine.
  - User identity is a settings field.
- **Project 5:**
  - Kitsu first, via its REST API with `urllib`. No new dependency, the same approach as `llm.py`.
  - Credentials stored in Windows Credential Manager (`win32cred`), never in plain config.
  - Pushes happen on submit or from a button.
- **Project 6:**
  - The model picks a query function via JSON-schema output; Python runs the SQL; the model phrases the answer. Small models are bad at arithmetic over raw rows.
  - When LM Studio is offline, show fixed quick answers.
- **Project 7:**
  - PyInstaller one-folder bundle with an Inno Setup installer.
  - Settings move out of `config.py` into `%APPDATA%`. `PROJECT_ROOTS` is currently hardcoded to `D:\` paths.
  - Data moves to `%LOCALAPPDATA%`.
  - Updates come from GitHub Releases. Publishing a release needs the user's OK.
  - Signing: Azure Artifact Signing is open only to individuals in the US and Canada, so the options are an OV certificate (about $150–300 a year, the user's money) or the Microsoft Store.

---

## 7. Known issues and deferred items

Full lists with reasoning live in the ledgers (§8). These are the ones most worth knowing:

- **Bare-topic research can still misfire on YouTube titles that merely mention a tool.** The lists are editable.
- **The rule-based fallback report lists *Learning: X* once per browser** (Firefox and Chrome separately), and the 120 s cutoff now applies per category group. This is cosmetic; the rule-based path rarely runs.
- **The Today "Projects touched" count includes *Learning: …* subjects.** Cosmetic.
- **Apps categorised `Other` are silently ignored by the save gate.** Watch for new file-creating apps that aren't in `APP_MAP`.
- **Test helpers built via `Tracker.__new__` don't set `_carry_end`.** Safe today, but fragile.
- **`gcal.png` trademark;** no LICENSE file; the large first commit was never split.

---

## 8. Where everything is

| What | Path |
|---|---|
| Phase 1 spec, plus the 3-phase vision (accuracy → nested reports → Obsidian) | `docs/superpowers/specs/2026-10-04-knowledge-base-design.md` |
| Phase 1 plan | `docs/superpowers/plans/2026-10-11-tracker-accuracy.md` |
| Project 1 spec | `docs/superpowers/specs/2026-10-18-attribution-fix-and-research-design.md` |
| Project 1 plan | `docs/superpowers/plans/2026-10-18-attribution-fix-and-research.md` |
| Parked Blender plugin design (do not build unless asked) | `docs/superpowers/specs/2026-10-12-app-context-blender-design.md` |
| Market research report (competitors, India vs international) | `reports/Studio activity tracker market.md`, notes in `research_notes/` (both untracked) |
| Phase 1 ledger | `D:\Script\Daily-Activity-Tracker\.superpowers\sdd\2026-10-11-tracker-accuracy\progress.md` |
| Project 1 ledger: every ruling, 24 deferred minors | `D:\Worktrees\dat-dev\.superpowers\sdd\2026-10-18-attribution-fix-and-research\progress.md` |
| Attribution check tool | `tools/attribution_check.py` |
| Claude's memory notes | `C:\Users\lunay\.claude\projects\D--Script-Daily-Activity-Tracker\memory\` |

---

## 9. How to resume

1. Ask whether the user has restarted the app, and whether they want `uiautomation` installed.
2. If a day has passed since the restart, run `tools/attribution_check.py --since <restart-date>` read-only and report the numbers.
3. Start **Project 2** in `D:\Worktrees\dat-dev`:
   1. Read `scheduler.py` and `summarizer.generate_report`.
   2. Write the design, then the plan.
   3. Run subagent-driven development.
   4. Deploy by fast-forwarding `feat/tracker-accuracy`.
4. Carry on through projects 3 to 7 in order. Stop only for the user inputs named in §6.
