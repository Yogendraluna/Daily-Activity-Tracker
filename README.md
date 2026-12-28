# Daily Activity Tracker

An automatic activity tracker + smart daily journal + to-do list for Windows.

It quietly watches which app is in focus and what you're doing inside it
(from the window title / open file name) — Blender, Unreal Engine, Chrome,
Brave, Claude, ChatGPT, VS Code, and everything else — then at a time you choose
writes a "what I did today" report. Unfinished to-dos carry over to the
next day, and full history is kept.

## How it works

- **Tracking** starts at **9:00 AM** unless you choose another time or all day,
  and keeps logging into the evening (after-hours work still counts). Idle time (lunch/breaks) is automatically
  paused, so it doesn't get counted as work.
- It records the foreground app + window title, coalesced into activity
  sessions. Switches are captured **the instant they happen** (an OS focus hook,
  not just polling). From the title it infers the **project/file** (e.g.
  `MyScene.blend`, `MyGame - Unreal Editor`).
- For **browsers** it reads the exact **site/URL** from the address bar (via
  Windows UI Automation — no browser extension needed), so research shows up as
  `YouTube`, `GitHub`, `Stack Overflow`, etc. instead of just a tab title.
- **Away time is precise**: a locked screen counts as away immediately, and a
  single break is capped so leaving the PC on never inflates "idle".
- **Project detection** prefers the real file path over the window title, and
  falls back to the title when no write is seen. You choose your project folders
  during setup or in **Settings**; when a file inside one of them is saved while
  an app is focused, that time belongs to the project. The tool is taken from
  the running application, so a PNG saved to `My Scene\Render\` from Photoshop
  is recorded as *My Scene · Photoshop*.
- **Corrections and rules** sit on top of the recording. What was recorded is
  never changed, so any of them can be undone.
- At **6:00 PM**, or the time you set, a **daily report** is written. You can regenerate it
  any time to include after-hours work.
- **To-dos** have checkboxes; unfinished ones **auto carry over** to tomorrow,
  and every day's list is kept in history.
- Everything is stored **locally** in SQLite; each report is also saved as a
  readable Markdown file under `data/reports/`.

## The dashboard

A dark, keyboard-accessible dashboard on a true-black base:

- **Today** — active/idle totals, a day-strip showing the whole working day as
  one colour-coded band, a donut of time by category, and a live timeline.
- **Review** — the day as a short list of blocks. Correct the project, the
  category or whether it counts as work, for a whole block or a single entry.
  The app then asks whether to do the same every time: just this once, from
  today, or for past days too. Time away can be marked as work, for a meeting.
- **Reports** — the summary as an editable work log (tasks, sub-tasks,
  statuses), time breakdown, per-day todos, and a date picker. If you correct a
  day after its report was written, the report offers to update itself.
- **Settings** — when to track, breaks, project folders, your rules, the report
  time, AI reports and autostart. Changes apply at once, without a restart.
- **Now playing** — a mini player for whatever Spotify (or any app) is playing,
  read from the Windows media session. No OAuth, no network.
- **Cover-art theming** — the accent colour is extracted from the current album
  art and contrast-clamped, so the whole UI shifts with the music while text
  stays readable. Drifting embers behind the UI take their colour from it too.

Charts are hand-drawn SVG and the webfonts are vendored, so the dashboard works
fully offline with no CDN and no charting dependency.

## Setup

```powershell
pip install -r requirements.txt
```

Windows only. `run.bat` picks an interpreter that actually has the dependencies,
so a machine with several Pythons on `PATH` still launches correctly.

The first launch opens a short setup in the dashboard: when to track, where your
projects are, and how reports are written. Nothing is recorded until you finish
or skip it. You can run it again from **Settings**.

### AI summaries — local LM Studio (optional)

Reports are simple summaries until you turn on **Write reports with AI** in
Settings. The narrative report then runs on a **local model in LM Studio** — free,
private, and offline. Setup:

1. Install [LM Studio](https://lmstudio.ai) and download **Google Gemma
   E4B** (or any chat model you like).
2. Open the **Developer** tab and click **Start Server** (default address
   `http://localhost:1234`).

3. In the dashboard, open **Settings**, turn on **Write reports with AI** and
   press **Test connection**.

No API key is needed. If LM Studio
isn't running, the app falls back to a clean rule-based summary, then
**automatically upgrades that report to a model-generated one** the next time it
sees LM Studio online (reports already written by the model are never
overwritten).

### Run the model only once a day (recommended — saves memory)

The app only calls the model **once, at report time** — never during tracking
(the all-day tracker is a tiny background loop that just reads window titles, no
model involved). So there's no reason to keep Gemma sitting in your VRAM/RAM all
day. Let LM Studio load it on demand and unload it when idle:

- In LM Studio, enable **Just-In-Time (JIT) model loading** — the server loads
  the model automatically when the daily report request arrives.
- Set **Auto-unload / idle TTL** (e.g. a few minutes) so the model frees your
  memory shortly after the report is written.

With those two settings on, Gemma occupies memory only for the ~15–60 s it
takes to write the report (the first request of the day is slower because it
loads the model), then unloads. You don't even have to keep the LM Studio
*window* open — just leave its server running, or open it around your report time and the
app will upgrade that day's report automatically.

### Environment variables (optional)

| Variable | Effect |
|----------|--------|
| `LM_STUDIO_URL` | AI server address, e.g. `http://localhost:1234/v1` |
| `LM_STUDIO_MODEL` | Use this model id |
| `AI_TODO_WORK_START` | When tracking starts, e.g. `09:00` |
| `AI_TODO_REPORT_TIME` | When the report is written, e.g. `18:00` |
| `AI_TODO_IDLE_THRESHOLD` | Seconds without input before a break |
| `AI_TODO_DATA_DIR` | Keep the database, reports and logs in this folder |
| `AI_TODO_PORT` | Dashboard port (default 8765) |
| `AI_TODO_DEV` | `1` shows the Test tab, for development |

The first five win over Settings, which then shows them as locked. Open a **new**
terminal after `setx` so the variables are picked up.

## Run

```powershell
python app.py
```

or double-click **`run.bat`** (launches with no console window).

A tray icon appears (bottom-right). Right-click it for:

- **Open Dashboard** – todos, today's activity, and reports in your browser
- **Generate Report Now** – build/refresh today's report
- **Pause / Resume Tracking**
- **Start on Login** – toggle Windows autostart
- **Quit**

The dashboard lives at **http://127.0.0.1:8765**.

## Autostart

Enable "Start on Login" from the tray menu (or the **Autostart** button on the
dashboard). This registers a logon-triggered **Scheduled Task** rather than an
`HKCU\...\Run` entry — on machines with Fast Startup enabled (the Windows
default) Run entries are silently skipped at logon, with no error anywhere.

## Files

| File | Purpose |
|------|---------|
| `app.py` | Entry point — tray icon, wires everything together |
| `tracker.py` | Foreground-window sampling + idle detection |
| `classifier.py` | App → category, window title → project inference |
| `summarizer.py` | AI + rule-based daily report generation |
| `scheduler.py` | Automatic daily report + daily to-do carry-over |
| `settings.py` | Your settings: defaults, checks, storage |
| `watcher.py`, `projects.py` | Watch the project folders; file path → project |
| `rules.py` | Stores corrections and rules |
| `effective.py` | The corrected day: recording + corrections + rules |
| `review.py` | Groups a day into blocks for the Review screen |
| `api_settings.py`, `api_review.py` | JSON API for those screens |
| `server.py` | Flask dashboard + JSON API |
| `database.py` | SQLite storage |
| `nowplaying.py` | Windows media session + cover-art palette extraction |
| `browser_url.py` | Address-bar capture, with a hard timeout |
| `applog.py` | File logging — `pythonw` has no console |
| `autostart.py` | Windows logon registration (Scheduled Task) |
| `data/` | SQLite DB, reports, logs (created on first run; gitignored) |

Troubleshooting lives in `data/tracker.log`: startup, a 15-minute heartbeat,
and a watchdog that reports (with a stack trace) if the tracker loop ever stalls.

## Privacy

Everything runs and stays on your machine, including the AI summary, which uses
your local LM Studio model. If you enter an AI address on another computer, your
activity text is sent there; Settings warns you about it. Fonts are vendored rather than loaded from a CDN,
and now-playing data comes from the Windows media session rather than a web API.

The only component that talks to the internet is the **optional** Google Calendar
plugin, and only once you connect it. Your credentials and token live in `data/`,
which is gitignored.

## Third-party assets

- Bundled webfonts (Fira Sans, Fira Code) are used under the SIL Open Font
  License 1.1 — see `static/fonts/LICENSE.txt`.
- `static/icons/gcal.png` is the Google Calendar logo, a Google trademark, used
  to label the integration.
