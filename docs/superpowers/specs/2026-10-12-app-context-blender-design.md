# App context — knowing what you do *inside* an app, starting with Blender

**Date:** 2026-10-12
**Status:** parked — deferred by the user on 2026-10-12, before review. Resume from here; nothing was built.
**Builds on:** `feat/tracker-accuracy` (Phase 1 — unmerged; Task 8 verification still pending)

## 1. Why

The tracker can say *"Blender, 2h 40m"*. It cannot say *"Beetle Car: modeling the
body for 1h 30m, unwrapping it for 20m, texture-painting the interior for an
hour"* — and that second sentence is what a work log and, later, a knowledge
graph actually need.

This spec adds **app context**: a small plugin running *inside* an application
reports what you are doing there, and the tracker turns it into an activity.
Blender is the first application. The design is a shared contract so that
Unreal, Substance Painter, ZBrush or a browser can be added later as a plugin
plus a classifier, without changing the tracker core.

## 2. What was measured

From the live database (197 Blender rows, 2.7 h):

| Finding | Evidence |
|---|---|
| The main window title never describes the work | Every main-window title is `<file>.blend - Blender` or `* (Unsaved) - Blender 5.2.x LTS`. Workspaces and modes never appear |
| Editor names appear only for popped-out windows | `UV Editor`, `Shader Editor`, `Image Editor` total under one minute, all of them separate pop-out windows |
| Much Blender work is unsaved | ~34 min of rows are `(Unsaved)`; the Phase 1 file watcher sees nothing until a save |
| Blender sessions are badly fragmented | Title churn (`*` toggling, pop-outs) splits a Blender day into 13–50 s rows |

From research:

| Finding | Source |
|---|---|
| `bpy.context.mode` exposes `EDIT_MESH`, `SCULPT`, `PAINT_TEXTURE`, `PAINT_WEIGHT`, `POSE`, … | Blender API, context mode items |
| `WindowManager.operators` is the operator registry — what was actually run | Blender API (bundled with the user's Blender MCP server) |
| `object_bake_pre/complete/cancel`, `render_init/complete/cancel`, `save_post`, `exit_pre` handlers exist | Blender API, `bpy.app.handlers` |
| `bpy.app.timers.register(fn, persistent=True)` runs on the main thread and survives file loads | Blender API, `bpy.app.timers` |
| Blender does not enforce *Allow Online Access*; add-ons must honour it. Whether localhost counts is undocumented | Blender developer notes |
| WakaTime's Blender add-on tracks per file only, ignores modes, and skips unsaved files | wakatime.com/blender, its GitHub README |
| Unreal (Python editor scripting), Substance Painter (Python, project events), ZBrush ≥2025.1 (Python) all expose in-app context; Photoshop UXP does only partially | Vendor API docs |

The conclusion that drives the design: **the information exists only inside
Blender.** No external observation of the window can recover it.

## 3. Decisions taken

| Decision | Choice |
|---|---|
| Granularity | Ten **activities**: Modeling, UV Unwrapping, Texture Painting, Shading / Materials, Sculpting, Rigging, Animation, Baking, Rendering, Geometry Nodes |
| Unsaved work | Counted, with its activities; labelled **Unsaved scene**; no project until saved |
| Where it appears | The **daily report** only |
| Report structure | **One task per project, one subtask per `.blend` file, activities inline** |
| Transport | A **state file** per process — no networking |
| Where classification lives | **In the tracker** (pure Python, testable), not in the plugin |
| Extensibility | A shared **app-context contract**; Blender is its first adapter |

The agreed report shape — this is the acceptance target:

```
1. Beetle Car — Blender · 3h 40m
   - [x] body.blend — Modeling 1h 30m, UV Unwrapping 20m
   - [x] wheels.blend — Modeling 50m
   - [x] interior.blend — Texture Painting 1h
```

Three Blender windows on one project produce **one** task with three subtasks,
because all three files resolve to the same project.

## 4. Architecture

```
 Blender (plugin)                    Tracker
 ─────────────────                   ───────────────────────────────────────
 timer every 2s ──writes──▶  %LOCALAPPDATA%\DailyActivityTracker\apps\blender-<pid>.json
                                         │
                       foreground is blender.exe, pid P
                                         ▼
                             appctx.read("blender", P)   (stale > 15s → None)
                                         ▼
                             appctx_blender.classify(ctx) → "UV Unwrapping"
                                         ▼
                   session key (app, document, activity) · source='app'
                                         ▼
               summarizer: project ▸ file ▸ activity  →  nested report task
```

### 4.1 The app-context contract (shared by every future plugin)

One JSON file per running process, replaced atomically:

```
%LOCALAPPDATA%\DailyActivityTracker\apps\<app>-<pid>.json
```

```json
{
  "schema": 1,
  "app": "blender",
  "pid": 12345,
  "ts": 1760262000.12,
  "document": "D:\\BlenderProjects\\Beetle Car\\Blender\\body.blend",
  "context": { "...": "app-specific, interpreted only by that app's classifier" }
}
```

- `document` is the open file's absolute path, or `""` when unsaved.
- Only `context` is app-specific. Everything outside it is read by generic code.
- Lives under `%LOCALAPPDATA%`, deliberately **outside** the watched project
  roots — otherwise the Phase 1 watcher would record the plugin's own writes as
  work.
- One file per process, so two open Blenders never collide; the tracker reads
  the one whose pid owns the foreground window.

### 4.2 The Blender plugin — `integrations/blender/`

A Blender extension (`blender_manifest.toml` + `__init__.py`), minimum Blender
4.2, tested on the user's 5.2 LTS. Permission declared: **files** only, with
the reason "Write activity state for the Daily Activity Tracker". No network
permission — none is used.

Every 2 seconds, via `bpy.app.timers.register(..., persistent=True)`, it writes
`context`:

| Key | From |
|---|---|
| `mode` | `bpy.context.mode`, evaluated under an explicit window override |
| `workspace` | the main window's active workspace name |
| `editors` | sorted set of editor types visible across all windows (`area.ui_type`) |
| `recent_ops` | newly registered operators since the last tick (`WindowManager.operators` diff), each stamped with the time first seen; last 10 minutes kept |
| `baking` / `rendering` | flags set by the bake / render start handlers and cleared by complete / cancel |
| `playing` | `screen.is_animation_playing` |
| `dirty` | `bpy.data.is_dirty` |

Rules for the plugin:

- **It never raises into Blender.** Every tick is wrapped; a failure is printed
  once and the tick is skipped.
- **It never touches the network** and never modifies Blender data.
- **It removes its own state file** on `exit_pre` and on unregister.
- **It stays cheap:** no `depsgraph_update_post` handler; target under 1 ms per tick.
- It is deliberately dumb. It reports facts; it decides nothing.

### 4.3 Tracker: the generic reader — `appctx.py` (new)

- `STATE_DIR` under `%LOCALAPPDATA%\DailyActivityTracker\apps`.
- `EXE_TO_APP = {"blender.exe": "blender"}` — the only per-app line outside a classifier.
- `read(app, pid, now) -> dict | None` — returns `None` for a missing file,
  malformed JSON, a `schema` it does not know, a pid mismatch, or a `ts` older
  than **15 seconds** (a crashed or hung Blender must not keep reporting).
- `CLASSIFIERS = {"blender": appctx_blender.classify}`.
- `context_for(exe, pid, now) -> AppContext(app, document, activity) | None`.
- `sweep()` — deletes `apps\*.json` files whose pid is no longer running, so
  files left behind by a crash do not accumulate. Called once at tracker start.
- Never raises; any error returns `None`, and the tracker falls back to today's behaviour.

### 4.4 Tracker: the Blender classifier — `appctx_blender.py` (new)

`classify(context, now) -> str`. Pure, no I/O, table-tested. First match wins:

| # | Condition | Activity |
|---|---|---|
| 1 | `baking` | Baking |
| 2 | `rendering` | Rendering |
| 3 | mode `SCULPT` or `SCULPT_CURVES` | Sculpting |
| 4 | mode `PAINT_TEXTURE` or `PAINT_VERTEX` | Texture Painting |
| 5 | mode `POSE` and (`playing`, or workspace `Animation`, or a keyframe operator in the last 3 min) | Animation |
| 6 | mode `PAINT_WEIGHT`, `EDIT_ARMATURE` or `POSE` | Rigging |
| 7 | mode `EDIT_MESH` and (a UV operator in the last 3 min, or workspace `UV Editing`) | UV Unwrapping |
| 8 | any other `EDIT_*` mode | Modeling |
| 9 | workspace `Geometry Nodes`, or editor `GeometryNodeTree` visible and a node operator in the last 3 min | Geometry Nodes |
| 10 | workspace `Shading`, or editor `ShaderNodeTree` visible and a node operator in the last 3 min | Shading / Materials |
| 11 | `playing` or workspace `Animation` | Animation |
| 12 | anything else | Modeling |

Operator families are matched by idname prefix: **UV** = `uv.`; **node** =
`node.`; **keyframe** = `anim.keyframe_`. "In the last 3 min" is measured
against the time the plugin first saw the operator, not the tick time.

Workspace names are Blender's defaults. A renamed workspace simply stops
matching and the mode rules still apply.

### 4.5 Tracker integration — `tracker.py`, `database.py`

- `_foreground()` additionally returns the foreground **pid**.
- When `appctx.context_for` returns a context for the foreground app, the
  session key becomes **`(app, document, activity)`** instead of `(app, title)`.
  Title churn — the `*` toggle, a popped-out UV editor — no longer splits the
  session, which removes Blender's fragmentation at the source. A change of file
  or activity does split it, which is exactly what the report needs.
- The session records `activity` and the document. At flush,
  `_resolve_project` gains a highest-precedence branch:
  **app context → file watcher → carry → title.** For an app-context session:
  `path = document`, `project = projects.resolve(document)`, falling back to the
  file name without extension when the file is outside every project root;
  `source = 'app'`. An unsaved document gives `project = NULL`, `path = ''`,
  `source = 'app'`.
- Schema, additive, following the existing `PRAGMA table_info` guard:
  `ALTER TABLE activity ADD COLUMN activity TEXT`. No backfill.
- `add_activity(..., activity=None)` — optional, so every existing caller is unaffected.
- With no plugin installed, or with a stale file, nothing changes: Blender is
  tracked exactly as it is today.

### 4.6 Report — `summarizer.py`, `database.py`

**Aggregation.** `_aggregate` adds, for rows with `source = 'app'`:
`(app, project) → document file name → activity → seconds`.

**Nested tasks built by code, not by the model.** `_app_context_tasks(agg)`
produces one task per `(app, project)`:

- task text: `<Project> — <App> · <total>`; for unsaved work, `Unsaved scene — <App> · <total>`.
  `<total>` is all of that project's app-context time, including any
  sub-minute pieces omitted below, so the parent always equals the real time.
- one subtask per document, `<file name> — <Activity> <dur>, <Activity> <dur>`,
  activities and files each ordered by time, descending; `done = 1`
- an activity under 1 minute is omitted from its file's list. A file under 1
  minute in total is omitted. A file over a minute whose activities are each
  under a minute shows its total alone: `<file name> — <dur>`.

These tasks are deterministic: the same activity rows always produce the same
structure. They cannot duplicate, because they are built from one aggregate row
per project.

**The model still writes everything else.** `_build_context` removes
app-context work from `WORK ITEMS`, which are the lines the model turns into
tasks, and lists it under a new `ALREADY RECORDED — do not list these as tasks`
section, so the 2–3 sentence summary can still mention it. The final task list
is the app-context tasks first, then the model's tasks, or the rule-based
tasks when the model is unavailable.

**Persisting subtasks — a gap found while designing.** `save_report`
currently deletes the day's subtasks and never writes the new ones; it inserts
only parent tasks (`database.py:388-397`). Nested output would render once in
the markdown, never reach the database, and disappear from the Reports tab, and
from the markdown on the first edit, since `rebuild_report_markdown` reads
subtasks back from the database. `save_report` must insert each task's
`subtasks` into `report_subtasks`.

## 5. Edge cases

| Case | Behaviour |
|---|---|
| 3 Blender windows, same project | One task, one subtask per file. Only the focused window accrues time, so hours are never tripled |
| Two windows with the *same* file | One subtask; time is summed |
| Unsaved scene | Time and activities counted; task `Unsaved scene — Blender`; no project |
| File outside every project root | Project = file name; still `source = 'app'` |
| Plugin not installed, crashed, or hung | State file absent or stale after 15 s → today's behaviour, silently |
| A render running in an unfocused Blender | Not counted — it is not where your attention is |
| Blender focused but you are idle | The tracker's existing idle detection applies unchanged |
| A workspace renamed | Mode-based rules still classify |
| `WindowManager.operators` behaves differently than documented | UV and node rules fall back to workspace and editor signals |

## 6. Verify first, before building on it

Two behaviours are documented but unverified in Blender 5.2 LTS, and the
classifier leans on them:

1. That `WindowManager.operators` records `uv.unwrap` / `uv.smart_project` /
   node operations, and how to detect a *new* entry between two ticks.
2. That `bpy.context.mode` and the active workspace resolve correctly inside a
   timer callback under an explicit window override.

Both can be probed live through the user's Blender MCP connection with
read-only code, once Blender is open. This is the first task of the plan.

## 7. Non-goals

- Any application other than Blender. The contract allows them; none is built.
- Per-operation detail in the report (*Smart UV Project ×3*).
- A dashboard panel, or a panel inside Blender.
- The model producing nested tasks itself — Phase 2's JSON-schema work. Here
  the nesting comes from code.
- Obsidian (Phase 3).
- Reclassifying historic Blender rows.
- Counting unattended renders or bakes as your time.

## 8. Risks

| Risk | Mitigation |
|---|---|
| The model still lists Blender work as a task, duplicating the nested one | Explicit `ALREADY RECORDED` section; visible in review; post-filter is a follow-up if it recurs |
| Operator registry unreliable → UV detection weak | Spike first (§6); workspace / editor fallback |
| A Blender update changes the API | Plugin wraps every access; failure means stale or absent state, which means today's behaviour |
| Plugin cost slows Blender | 2 s timer, no depsgraph handler, budget under 1 ms per tick |
| State files accumulate after crashes | Stale files are ignored; the tracker deletes `apps\*.json` whose pid is no longer running |
| Stacking on an unverified branch | Recommend running Phase 1's Task 8 and merging before this starts |

## 9. Testing

- `appctx_blender.classify` — table-driven across every rule, including the
  precedence cases (baking while in edit mode, Pose mode while playing).
- `appctx.read` — missing file, malformed JSON, unknown schema, pid mismatch,
  stale timestamp; all return `None` and never raise.
- Tracker — the session key splits on activity and on document but **not** on a
  title change; precedence app > watcher > carry > title; unsaved gives
  `project NULL, source 'app'`.
- Report — **three files in one project produce exactly one task with three
  subtasks** (the acceptance target in §3, as a test); unsaved gives
  `Unsaved scene`; sub-minute entries are omitted; app-context work is absent
  from the model's `WORK ITEMS`.
- `save_report` — subtasks persist, and survive `rebuild_report_markdown`.
- Migration — the `activity` column is added to a pre-change table, and history
  is unchanged.
- The plugin itself needs `bpy` and cannot run under pytest. It is verified in
  the real Blender through the MCP connection, then with a day of real use.

Per the project's conventions: never touch the live app on `:8765`; throwaway
days are cleared afterwards; fully restart the app after any Python change.
