# Attribution fix and research time — design

**Date:** 2026-10-18
**Status:** approved — the user delegated all remaining calls on 2026-10-18 ("go with whatever recommended settings suit the project best")
**Builds on:** `feat/tracker-accuracy` (Phase 1), which is running live but not merged.
**Is:** project 1 of 7 in the roadmap from the market research. Projects 3–5
(clients and timesheets, connectors, shot attribution) all depend on project
attribution being right, so this comes first.

## 1. Why

Phase 1 credits a project to an activity session when a file under a project
root (`D:\BlenderProjects`, `D:\Script`) is written while that session is in
the foreground. It has been running against real work since 11 October, and
most of what it credited is wrong:

| Credited as | Time | What actually wrote the file |
|---|---|---|
| DLSS 5 Manager → Expo-Tracker | 9.7 min | `Expo-Tracker\database\http_cache\…\*.json`, written by the running program |
| Apple TV → Expo-Tracker, QuantLab | 2.9 min | The same cache, plus QuantLab's `data\paper\eod_log.txt` |
| Terminal → QuantLab | 0.5 min | `eod_log.txt`, written by a running trading bot |
| Claude / Firefox → Daily-Activity-Tracker | 7.8 min | AI research agents writing a market report into the repo |
| VS Code, Blender | 0 of 26 min | — |

There are two causes:

1. **Background writers.** Programs running inside a project root write
   caches and logs continuously, and the filter does not recognise
   `http_cache` folders or `*_log.txt` files.
2. **Blind correlation.** Any write is credited to whatever app is focused,
   even a video player.

Separately, the user's browser time contains real work that is never
connected to a project. They have 20.9 h on YouTube, and the single largest
item is about 5½ h of *How to Make Your First Game in Unreal Engine 5*. The
rest is a mix of tutorials, tech talks, game streams and entertainment.

## 2. Goals

- **A file write is credited only to an application that actually creates
  files**, never to browsers, AI assistants, chat apps, video players, games
  or unknown apps.
- **Caches and logs written by running programs are never treated as work.**
- **Browser research counts as work**: tutorials, courses, docs, and tech /
  AI / developer talks. It is credited to the project it was for when that is
  clear, and otherwise shown as learning under a topic.
- **Browser entertainment is excluded from work**, as games already are.
- After a day or two of real use, re-running the §1 breakdown shows no writes
  credited to Browser, AI Assistant, chat, video or unknown apps.

## 3. Non-goals

- Classifying pages with an AI model.
- Treating browser downloads into a project folder as a project link. A
  download is indistinguishable from a background write at the
  file-system level, so this would reintroduce exactly the errors this
  design removes.
- Rewriting history. Rows written since 11 October keep their `source`
  values and can be identified by them.
- Nested report tasks: one task per project with subtasks. That is
  roadmap project 3's job.

## 4. Anti-goals — failure even if it technically works

- **Guessing something into a project.** An unclear page stays plain browser
  time. Leaving a project blank is acceptable; showing the wrong project is
  not.
- **Crediting the Claude app** with the files an AI agent edits. The user
  decided this explicitly.
- **Counting entertainment as research** because it mentions a tool, e.g. a
  game stream played in Unreal.

## 5. Decided

**By the user:**
- File writes are credited only to applications that create files. Browsers,
  the Claude app, chat apps, video players and games are excluded.
- Browser research counts as work: tutorials and learning, and also AI, tech
  and developer talks such as *OpenAI Dev Day 2026* and *The 7 Skills You Need
  to Build AI Agents*.
- Research is credited to the project it was for; entertainment is not.
- Shows, films and streams watched to relax are excluded from work. That
  includes streaming sites and the desktop Apple TV app, not only YouTube.
  The user confirmed this ("a show you watch to relax shouldn't count").

**My calls (the user saw them proposed and did not object; listed so they can
be checked):**
- Classification uses **editable word lists and site lists**, not AI.
- Research is credited to the project of the last file-creating session if
  that session ended **no more than 15 minutes** before the research began.
  Otherwise it is shown as **Learning: \<topic\>**, for example *Learning:
  Unreal Engine*.
- **YouTube Studio pages** (`studio.youtube.com`: channel analytics,
  customization, live streaming) count as **work on the user's YouTube
  channel**. They are neither research nor leisure.
- **PureRef** and **RealityScan**, both present in the user's project
  folders and data, are added to the app table as file-creating apps.
- **AI chat in a browser** (`chatgpt.com`, `claude.ai`, `gemini.google.com`)
  is classified as **AI Assistant**, the same as the desktop Claude and
  ChatGPT apps. It is not research, and it is never linked to a project. It
  still counts as work. Without this, ~330 minutes of ChatGPT tabs would
  become *research* through the word "gpt", and could be linked to a project
  by timing alone.
- **`github.com` is not a docs site.** It is mostly the user's own
  repositories, so it stays plain browser time unless the title matches.
- **Only folder-verified projects anchor research.** A research page links to
  the last file-creating session whose project came from a real path
  (`source` `path` or `carry`), never to a title-derived guess.
- **A study sitting stays together.** A linked research page extends the
  15-minute window, so back-to-back tutorials all stay on the project. The
  chain breaks when any session that is neither research nor idle lasts two
  minutes or more.
- **Displaced saves are measured, not engineered around yet.** The watcher
  keeps only the newest write in a session's window. A running program that
  writes a non-log file (`state.json`, a CSV) inside a root can still
  displace a real save during a Coding session. §6.2's filters and §6.1's
  gate remove every case seen so far; §8 measures whether this one occurs
  before anything more complex is built.

## 6. Design

### 6.1 Only file-creating apps get credit — `tracker.py`, `classifier.py`

A watcher hit is accepted in `_resolve_project` only when the session's
category is in a new `AUTHORING_CATEGORIES` set:

```
Coding, 3D / Modeling, 3D / Texturing, 3D / Photogrammetry, Game Dev,
2D / Design, Video / Motion, Video / Editing, Documents, Notes
```

Everything else is excluded: Browser, AI Assistant, Communication, Music,
System, Leisure, Recording, the new research categories, and `Other`, which
is every unknown executable. That covers *DLSS 5 Manager* and *Apple TV*. The
carry follows the same rule: only an accepted path hit can start one, and
only the same app can continue it, as today. A non-authoring session
(browser, video, AI chat) neither uses nor clears the carry, so looking
something up and returning to the same app keeps its project; switching to a
different file-creating app ends it. The carry also expires after 15 minutes
(`CARRY_EXPIRY`) without a file-creating session of that app, i.e. one that
wrote a file or itself carried the project; each such session refreshes it.
Without this, an app reopened after an evening of games would inherit the
afternoon's project.

`APP_MAP` gains:

- `pureref.exe` → PureRef, `2D / Design`
- `realityscan.exe` → RealityScan, `3D / Photogrammetry`
- `appletv.exe` → Apple TV, `Leisure`, along with any other desktop
  streaming-service apps found in the user's data
- `adobe premiere pro.exe` → Premiere Pro, `Video / Editing`. Found during
  planning: the existing `premiere.exe` entry never matches the real
  executable, so Premiere has been categorised as `Other`. Under the
  authoring gate its saves would be silently ignored.
- `meldstudio.exe` → Meld Studio, `Recording`
- `lockapp.exe`, `shellexperiencehost.exe`, `searchhost.exe` → `System`.
  The Windows lock screen alone has 4.2 h counted as work today.

The builder should confirm the exact executable names on the user's machine.

The Terminal stays a file-creating app, since it falls under `Coding`. Its
false positive in §1 came from a bot's log file, which §6.2 filters out.

**Decided:** The user delegated this call. The Terminal keeps the right to
claim files. Excluding it would throw away the user's own scripting work. The
trade-off is accepted knowingly: a command-line AI agent editing files from a
Terminal counts as the user's work. The AI agent the user actually works with
runs inside the Claude desktop app, which is already excluded, so this case
is rare for them.

### 6.2 Caches and logs are never work — `watcher.py`

- `IGNORED_SEGMENTS` gains: `cache`, `caches`, `http_cache`, `tmp`, `temp`.
- A new filename rule ignores log files. A file is ignored when its stem,
  case-folded, is `log` or ends with `_log`, `-log` or `.log`. That catches
  `eod_log.txt` and `server-log.json` but not `changelog.md` or `blog.md`.
- Both additions are covered by the existing guard test asserting that no
  configured root contains an ignored segment.

### 6.3 Classifying browser pages — new `research.py`, pure

`classify_page(title, url) -> (kind, topic)`. `kind` is one of `research`,
`leisure`, `channel`, `assistant`, or `None`. `topic` is a display name or
`None`.

Normalisation: strip U+200E / U+200F marks, YouTube's notification counter
(`(7) `), trailing ` - YouTube` and browser suffixes, and case-fold.

**URLs are not captured on this machine** (the app's interpreter lacks
`uiautomation`; none of 26,376 rows has a URL), so every host rule has a
title fallback in the same slot, and a bare topic needs a title that shows
the page is a video or a search. Title-only, a bare topic also matched
ChatGPT chats, the user's own portfolio page and *Download - Obsidian*
(~458 min of false research on real data).

Rules, first match wins:

| # | Condition | kind |
|---|---|---|
| 1 | URL host is `studio.youtube.com`, or the title's last ` - ` segment is `YouTube Studio` | channel |
| 2 | URL host is an **AI chat** host; or, unless the title ends ` - YouTube` / ` - Google Search`, its first segment is `ChatGPT` or its last segment (or whole title) is `ChatGPT`, `Claude` or `Gemini` | assistant |
| 3 | URL host is a **streaming** host, or the title's last segment is a **streaming site name** | leisure |
| 4 | title contains a **strong learning** phrase | research |
| 5 | title contains a **leisure** phrase | leisure |
| 6 | title contains a **tech topic** and either ends ` - YouTube` / ` - Google Search` or the URL is a docs site; or the URL is a **docs / learning site** | research |
| 7 | otherwise | `None` — stays plain browser time |

Strong learning beats leisure, so *Unreal Engine 5 gameplay programming
tutorial* is research. Leisure beats a bare topic mention, so *Black Myth:
Wukong gameplay* is leisure even though the game runs on Unreal.

Seed lists, all user-editable in `config.py`:

- **Strong learning:** tutorial, how to, course, beginner, guide, tips,
  tricks, explained, breakdown, masterclass, lesson, crash course, deep dive,
  getting started, in N minutes
- **Leisure:** gameplay, game play, let's play, playthrough, full game, boss
  fight, live:, 🔴, trailer, crate opening, reaction, highlights, full tour
- **Tech topics → topic name:**
  - unreal, ue5, ue4, unreal fest, metahuman, niagara, blueprint → *Unreal Engine*
  - blender → *Blender*
  - substance, zbrush, maya, houdini → the tool's own name
  - claude, openai, chatgpt, gpt, llm, ai agent, mcp, dev day, prompt → *AI tools*
  - python, kafka, react, javascript, coding agent, codebase → *Programming*
  - shader, lighting, rendering, optimization, game thread → *3D / Real-time*
  - obsidian → *Obsidian*
- **Docs / learning sites:** `docs.*`, `learn.*`, `developer.*`,
  `dev.epicgames.com`, `docs.blender.org`, `stackoverflow.com`, `arxiv.org`
- **AI chat hosts:** `chatgpt.com`, `chat.openai.com`, `claude.ai`,
  `gemini.google.com`
- **Streaming hosts:** `twitch.tv`, `kick.com`, `tv.apple.com`,
  `netflix.com`, `primevideo.com`, `hotstar.com`, `jiocinema.com`,
  `disneyplus.com`, `music.youtube.com`.
- **Streaming site names in titles:** `1shows`, `1tube`, `twitch`, `kick`,
  `watch live on kick`, `netflix`, `prime video`, `hotstar`, `jiocinema`,
  `disney+`, `apple tv`. Found during planning:
  the user's `… - 1Shows` rows (about 15 h, e.g. *Game of Thrones (2011-2019)
  - 1Shows*) have **no URL recorded**, so a host rule cannot catch them. A
  title whose last ` - ` segment, after the browser suffix is stripped, is
  one of these names is leisure. This check runs together with rule 3.

`topic` is the first matched topic's display name, or `General` when a
research page matched only through a learning phrase or a docs site.

Expected results on the user's real titles. These double as test cases:

| Title | kind, topic |
|---|---|
| How to Make Your First Game in Unreal Engine 5 in 2026 - Full Beginner Course | research, Unreal Engine |
| 1-hour of Unreal GPU Optimization Tips & Tricks | research, Unreal Engine |
| Optimizing the Game Thread \| Unreal Fest 2024 | research, Unreal Engine |
| Kafka Tutorial for Beginners | research, Programming |
| OpenAI Dev Day 2026: Everything Announced in 15 Minutes | research, AI tools |
| The 7 Skills You Need to Build AI Agents - YouTube | research, AI tools |
| Conversational MetaHuman - Case Study | `None` |
| ChatGPT - Logo | assistant |
| Watch Severance - Apple TV | leisure |
| 🔴 LIVE: … Black Myth: Wukong Gameplay \| Epic Boss Fights | leisure |
| Quarantine Zone (FULL GAME PART 1) | leisure |
| The Amazing Louvre Museum Abu Dhabi - Full Tour 4K | leisure |
| Channel analytics (on studio.youtube.com) | channel |
| Creating is hard until you do this. | `None` |

### 6.4 Tracker integration — `tracker.py`, `database.py`

- For a browser session, the category comes from `classify_page`:
  `Research`, `Leisure`, `YouTube Channel`, `AI Assistant`, or `Browser` as
  today when the kind is `None`. The browser session key is already `(app, title)`, so each
  video or page is its own session and gets its own classification.
- The tracker remembers the **last file-creating session whose project came
  from a real path** (`source` `path` or `carry`), as `(project, end_ts)`,
  updated at flush. A research session that gets linked moves `end_ts` to
  its own end, so a run of tutorials stays on the project. Any session that
  is neither research nor idle and lasts two minutes or more clears it.
- At flush of a `Research` session:
  - if that remembered session ended at most 15 minutes before this session
    started, `project` is set to it and `source = 'research'`;
  - otherwise `project = NULL`, the topic is stored, and `source = 'learning'`.
- A `YouTube Channel` session gets `project = 'YouTube channel'` and
  `source = 'channel'`.
- Schema change, additive, using the existing `PRAGMA table_info` guard:
  `ALTER TABLE activity ADD COLUMN topic TEXT`. No backfill.
- `add_activity(..., topic=None)`, optional, so existing callers are
  unaffected.

### 6.5 Report — `summarizer.py`

- `Leisure` is already in `NON_WORK_CATEGORIES`, so browser entertainment
  leaves the work list **once aggregation can tell the rows apart**.
- **Aggregation must be re-keyed.** Today `_aggregate` groups by
  `(app, project)` and stores one category per group, last write wins.
  Every browser row with no project (leisure, learning, plain browsing) lands
  in the same `(Firefox, "General")` group, so one category relabels all the
  others as work or non-work. The key must include the category, and the
  topic for learning rows.
- **Research with a project:** in the context given to the model, these rows
  are labelled as research for that project, so the model can fold them into
  the project's line. The rule-based fallback lists them as
  *\<project\> — research (\<n\> videos/pages)*.
- **Learning without a project:** grouped by topic into one item each, e.g.
  *Learning: Unreal Engine · 2h 50m*, with up to three titles listed for the
  model. The rule-based fallback lists them the same way.
- **YouTube channel** time appears as its own work item.

### 6.6 Merge

Once the §8 check passes on real use, Phase 1 and this work are merged to
`main` together. The user is asked before the merge happens.

## 7. Constraints

- Windows only, no new third-party dependency, no network access, as in Phase 1.
- Every word and site list lives in `config.py` and can be edited by the user.
- A failure in page classification must never break tracking. It falls back
  to `Browser`.
- Never disturb the live app on `:8765`. Use throwaway test days, and fully
  restart the app after a Python change.

## 8. How we will know it worked

After one to two days of real use, re-run the §1 breakdown:

- **zero** rows with `source = 'path'` or `'carry'` on Browser, AI Assistant,
  Communication, video players, games or `Other`;
- no `http_cache` or `*_log.*` paths anywhere in `activity.path`;
- YouTube time split into research, leisure, channel and plain browser time,
  checked by eye against the §6.3 table;
- streaming-site and Apple TV time absent from the work list;
- no path in a Coding session that belongs to a program's own state or data
  files. If one appears, the displaced-save case in §5 is real and becomes
  the next fix;
- VS Code and Blender saves under a root **do** get credited. VS Code got 0 of
  24 minutes in §1, and the check must establish whether that was because
  nothing was saved under a root, or because of a bug.

## 9. Tests

- `research.classify_page` — table-driven, including every row of §6.3, plus
  precedence cases: strong learning beats leisure, leisure beats a bare topic.
- Filter — `http_cache`, `cache`, the log-stem rule, and the negatives
  `changelog.md` and `blog.md`.
- Authoring gate — a write during a Browser, AI Assistant or `Other` session
  is not credited, and does not start a carry; a write during `Coding` or
  `3D / Modeling` is credited.
- Research linking — research within 15 minutes of a file-creating session
  takes its project; after 15 minutes it becomes learning with a topic; a
  YouTube Studio page becomes channel work.
- Migration — `topic` is added to a pre-change table and history is unchanged.
- Summariser — learning is grouped by topic; leisure is absent from work.

## 10. Left to the builder

- The exact module and function structure.
- Extending the seed word lists, provided the §6.3 table still holds.
- How titles are shortened when shown in the report.
