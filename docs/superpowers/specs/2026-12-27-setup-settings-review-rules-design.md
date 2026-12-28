# Setup, settings, day review and learned rules: design

**Date:** 2026-12-27
**Status:** approved by the user on 2026-12-27.

Items marked **(call)** are choices made by the designer, not requested by the
user. Change any of them.

## 1. Why

The tracker should work for anyone on Windows, not only the person who built
it. Two things stop that today:

- **It cannot be set up without editing code.** Work hours, project folders and
  word lists live in `config.py`, including folders from the builder's own PC.
- **It cannot be corrected.** Users can edit the report text, but not the
  tracked time underneath, so the same mistake returns the next day.

## 2. Goals

1. A new user gets from first launch to tracking without opening a file.
2. Every setting an ordinary user needs is on a screen and applies without a restart.
3. A user can correct any part of a day in a few clicks, and undo it.
4. "Always do this" turns a correction into a rule the user can see, edit and remove.
5. Today, Reports, the AI and the exported file all show the corrected day.

**The design has failed if** review becomes a daily chore, a rule appears that
the user did not ask for, recorded history is lost, or the app needs project
folders or AI to be useful.

**Not included:** the Windows installer, clients, billing and exports, team
features, app-specific plugins (Blender, Claude Code and others), AI-suggested
rules, renaming or merging projects, splitting one entry in two, adding time
the tracker never saw, and new non-AI report wording.

## 3. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A, chosen by the user** | Keep the recording; store corrections and rules separately and apply them when a day is read | Everything can be undone and rules can reach past days. Every reader must use the corrected view |
| B | Overwrite the recorded entries | Quickest, but a bad rule could permanently damage history |
| C | Draft a separate timesheet to confirm daily | Closest to billing, but a chore for people who only want a journal |

A timesheet can be added on top of A later.

## 4. What the user sees

### 4.1 Setup (first launch)

Four short steps, each with **Back** and **Skip**.

```
Welcome                                                  Step 1 of 4
This app notes which app and window you are using, and when.
It stays on this PC. It does not record keystrokes or screenshots.

When should it track?   (•) From [09:00]   ( ) All day
Write my report at      [18:00]
                                      [Skip setup]  [Next]
```

| Step | Content |
|---|---|
| 1. Hours | The privacy statement above, tracking start, report time |
| 2. Project folders (optional) | **Add folder**, then choose "each folder inside is a project" or "this folder is one project". Shows the project names it found |
| 3. AI reports | Off, or on using LM Studio. **Test connection** says plainly whether a model answered |
| 4. Start | "Start with Windows" on/off, then **Start tracking** |

- On a new install, **nothing is recorded until the user presses Start tracking
  or Skip setup**, and no report is written before then. **(call)**
- Skipping uses the defaults: from 09:00, report at 18:00, no folders, AI off,
  start with Windows off. **(call)**
- An install that already has activity never sees setup. It can be reopened
  from Settings.

### 4.2 Settings (new tab)

| Group | Settings |
|---|---|
| Tracking | Start time or all day; minutes without input before a break (1–60, default 3) |
| Project folders | Add, remove, change type; shows a warning if a folder is missing |
| Reports | Report time; AI on/off; server address; model (automatic, or pick from the list); Test connection |
| Rules | The rule list (4.4) |
| App | Start with Windows; run setup again |

Changes save immediately and apply within one tracking cycle (about 5 seconds).
The report time applies within 30 seconds; if today's report has already been
written automatically, the new time starts tomorrow.

The current **Test** tab can insert sample data and delete a day, so it is
hidden unless `AI_TODO_DEV=1` is set. **(call)**

### 4.3 Review (new tab)

```
Review   < Sunday 27 December >                    [Mark day as reviewed]
3 blocks could use a look

 !  10:05–11:25   Chrome      1h 02m   No project      [Edit]
    11:10–12:40   Photoshop   1h 21m   Client A        [Edit]
    12:40–13:10   Away        30m      Break           [Edit]
 !  13:10–14:00   Discord     45m      No project      [Edit]
    Quick switches  14m in total                       [Show]
```

**Edit** opens: project (pick or type a new one), category (pick or type a new
one), and **Counts as work** on/off. Then:

```
Saved. Do this every time?
  Chrome, when the title contains [ Figma      ]
  Would also have matched 14 entries in the last 30 days.
[Just this once]   [Always, from today]   [Always, and fix past days]
```

- Expanding a block shows the entries inside, so one can be corrected alone.
- Every save shows **Undo**. "Reset to original" is always available on a
  corrected block.
- An **Away** block can be given a project and marked as work, for a meeting or
  phone call away from the PC. It then counts as active time. Rules never
  apply to away time.
- The entry in progress is shown but cannot be edited until it ends.
- "Could use a look" means a block of 10 minutes or more that counts as work
  and has no project. It is a hint, never a requirement. **(call)**
- **Mark day as reviewed** only stores a tick. Nothing is locked.

### 4.4 Rules list

Each rule reads as a sentence: *"Chrome, title contains Figma → Client A,
counts as work"*. Users can edit it or remove it. Removing asks which they mean:

- **Stop from today:** earlier days keep the result.
- **Undo everywhere:** every day returns to how it was without the rule.

### 4.5 Reports

A report's written lines are not changed behind the user's back. If a day was
corrected after its report was written, the report shows *"This day has changed
since the report was written. [Update report]"*. Hand-edited reports still ask
before being overwritten. Time totals always show the corrected day.

## 5. How it works

### 5.1 Settings store: `settings.py` (new)

- One table, `settings(key PRIMARY KEY, value)`, values as JSON. It lives in the
  existing database so it is included in the automatic backups.
- `settings.get(key)` is the only way to read a setting. Order: environment
  variable (those supported today), saved value, default.
- `settings.set(key, value)` validates, saves and tells listeners.
- An unreadable saved value is logged and the default is used. It must never
  stop tracking.
- Code that imports these values from `config.py` at startup (tracker,
  scheduler, projects, watcher, llm, classifier) reads them through
  `settings.get` when needed instead. Paths, port and safety timeouts stay in
  `config.py`.

| Key | Default |
|---|---|
| `setup_done` | false |
| `track_from` | `"09:00"`, or `null` for all day |
| `report_time` | `"18:00"` |
| `idle_minutes` | 3 |
| `project_roots` | `[]`; items are `{path, kind}`, kind is `children` or `single` |
| `ignored_folders` | `[]` |
| `extra_leisure_apps`, `extra_game_folders` | `[]` |
| `ai_enabled`, `ai_enabled_since` | false, null |
| `ai_url`, `ai_model` | `http://localhost:1234/v1`, `""` (automatic) |

`ignored_folders`, `extra_leisure_apps` and `extra_game_folders` exist so
current installs lose nothing. They have no screen; rules cover the need.

### 5.2 Project folders

- `projects.resolve()` supports both kinds. `children`: the first folder below
  the root is the project, as today. `single`: the root's own name is the
  project. The longest matching root wins.
- Changing folders stops the current watcher and starts a new one. If it cannot
  start, tracking continues using window titles.
- Refused with a clear message: a whole drive, the Windows and Program Files
  folders, AppData, the user's profile folder itself, and relative paths.
  Subfolders such as Documents are allowed.
- **Add folder** opens the normal Windows folder window through `pywin32`
  (already installed). A text box for pasting a path is the fallback.

### 5.3 Corrections and rules

```sql
corrections      (id, day, changes, created_ts, undone_ts)
correction_items (correction_id, activity_id)      -- entries it applies to
rules            (id, app, title_contains, site, detected_project,
                  changes, from_day, until_day, created_ts, updated_ts, removed_ts)
day_reviews      (day PRIMARY KEY, reviewed_ts)
```

- `changes` is JSON holding only what was changed, from `project`, `category`
  and `is_work`. `{"project": null}` means "no project"; a missing key means
  "leave as detected".
- `activity` is never updated by this feature.
- A rule needs at least one condition; all its conditions must match. App,
  site and detected project match exactly, title by "contains". All ignore case.
- `from_day` null means all past days. `until_day` is the first day the rule no
  longer applies. `removed_ts` disables it everywhere.

**Which value wins**, for each of project, category and is_work:

1. the newest correction that is not undone and sets that value;
2. the winning rule, if it sets that value;
3. what the tracker detected (`is_work` comes from the category, as today).

For each value, the matching rule that sets it with the most conditions wins,
then the newest, so two rules that set different things both apply.
Rules always test the **detected** values, so rules cannot trigger each other.

### 5.4 The corrected day: `effective.py` (new)

`effective.day_rows(day)` returns the day's entries with corrections and rules
applied, plus where each value came from. **This is the only source for
anything shown or reported.** To change over:

- `summarizer._aggregate`, which feeds Today, Reports, the AI and the export.
  Its grouping key gains `is_work`, and `_is_work(category)` checks in
  `summarizer.py` and `server.py` use the entry's own value instead;
- `summarizer._subject`, so a project set by a correction or rule is shown on
  Research entries instead of "Learning: …", and clearing it restores that;
- the timeline in `/api/today`, and the live entry (rules only).

An Away entry marked as work leaves the break total and joins the active total.

The tracker's own logic (`tracker.py` carry and research linking) keeps using
detected values, so a correction never changes how later time is recorded.

If applying corrections fails, the error is logged and the detected values are
shown. A bad rule must never hide a day.

### 5.5 Blocks: `review.py` (new)

- Entries with the same project, category and work value form one block. With no
  project, app and category are used instead.
- Review shows a project only when it came from a correction, a rule, a folder
  or linked research, or from the window title of an app that creates files.
  For browsers and other apps, today's "project" is only a page or window name
  ("YouTube", "New Tab"), so Review treats it as no project. Today and Reports
  keep their current labels.
- An entry joins the latest matching block if that block ended no more than 15
  minutes earlier.
- Blocks under 2 minutes are gathered under **Quick switches**.
- A block's time is the sum of its own entries, so block times plus quick
  switches always equal the day's total. Blocks can overlap on the clock.
- A correction applies only to the entries in that block.

Tested on 80 real days with over 2 active hours, from one user: a median of 375
entries became **19 blocks** (39 or fewer on 90% of days), with 4% of time in
quick switches. Projects from window titles were not grouped by name in that
test, so real counts may be somewhat higher. Check again during the build.

### 5.6 Suggested rule wording

| Entry | Suggested condition |
|---|---|
| Has a project detected from a folder | That detected project |
| Browser with a known address | That site |
| Browser without an address | App and title contains, with the page title filled in to shorten |
| Any other app | That app |

The user can change the condition before saving. An empty title is not accepted.
The match count uses the last 30 days. "Always" saves both the correction and
the rule; **Undo** reverses both.

### 5.7 AI setting

- AI off: the simple report is written, and the background upgrade does not run.
- Turning AI on records `ai_enabled_since`. Only simple reports from that day
  onward are upgraded automatically, so months of old ones are not rewritten.
- A server address outside this PC is allowed, with a warning that activity
  text will be sent there. **(call)**

### 5.8 Server

New JSON endpoints under `/api/settings`, `/api/setup`, `/api/review` and
`/api/rules`. They get the existing localhost-only and cross-site protection,
and are not reachable from the phone capture page. Input is checked on the
server: lengths, real dates, and entries that belong to the given day.

"Clear day" also removes that day's corrections and review tick.

## 6. Moving existing installs over

1. The database is backed up at startup, as today. New tables are added;
   existing ones are untouched.
2. Before the builder's own folders are taken out of `config.py`, a one-time
   script copies the current values into settings: 10:00 start, 18:30 report,
   folders, ignored folders, game folders, AI on, setup done.
3. Any other install with activity but no saved settings gets `setup_done = true`, and
   AI stays on with `ai_enabled_since` set to that day.
4. With no corrections or rules, every past day must show exactly the same
   totals as before. This is a release check.

Going back to the older version is safe: it ignores the new tables. It would,
however, need the old `config.py` values.

## 7. Build order

Each stage works on its own and can go live separately.

| Stage | Delivers | Done when |
|---|---|---|
| 1. Settings | Settings store, Settings tab, folder types, live changes, moving the existing install | No personal paths in `config.py`; every setting applies without a restart; the current install behaves the same |
| 2. Setup | First-launch steps, consent before recording, hidden Test tab | A clean data folder goes from launch to tracking without a file being edited |
| 3. Review and rules | Corrected day, blocks, corrections, rules, report notice | Goals 3–5 work, and the unchanged-totals check passes |

## 8. Testing

- **Settings:** order of sources, bad values, live changes reaching the tracker and watcher.
- **Folders:** both kinds, nested roots, refused locations, missing drives.
- **Corrected day:** every precedence case, "no project" against "not changed",
  undo, both ways of removing a rule, rule dates, away time, failure fallback.
- **Blocks:** times always add up to the day's total; correcting a block leaves
  other entries alone.
- **Unchanged totals:** old and new code compared over a copy of the real
  database, all days, with no corrections.
- **Screens:** full run through setup, settings and review on a spare port with
  a temporary database. The live app is not touched.

The test run currently writes into the live `data/tracker.log`. Stage 1 fixes
that, since every later test run would add to it.

## 9. Known limits

- Without the optional `uiautomation` package, web addresses are not captured,
  so site conditions are not offered and browser rules use page titles.
- Breaks are recorded for at most 30 minutes. Longer absences leave a gap that
  cannot be filled in this version.
- Built-in research topics lean towards 3D and programming. Rules can override
  the result, but the topic list itself is not editable on screen yet.
- If the PC is off at report time, that day's report is still not written
  automatically.
