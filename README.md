# Daily Activity Tracker

An automatic activity tracker + smart daily journal + to-do list for Windows.

It quietly watches which app is in focus and what you're doing inside it
(from the window title / open file name) — Blender, Unreal Engine, Chrome,
Brave, Claude, ChatGPT, VS Code, and everything else — then at **6:30 PM**
writes a smart "what I did today" report. Unfinished to-dos carry over to the
next day, and full history is kept.

## How it works

- **Tracking** starts at **10:00 AM** and keeps logging into the evening
  (after-hours work still counts). Idle time (lunch/breaks) is automatically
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
- At **6:30 PM** a **daily report** is auto-generated. You can regenerate it
  any time to include after-hours work.
- **To-dos** have checkboxes; unfinished ones **auto carry over** to tomorrow,
  and every day's list is kept in history.
- Everything is stored **locally** in SQLite; each report is also saved as a
  readable Markdown file under `data/reports/`.

## Setup

```powershell
cd E:\Script\AI_Todo
pip install -r requirements.txt
```

### AI summaries — local LM Studio (Gemma)

The smart, narrative report runs on a **local model in LM Studio** — free,
private, and offline. Setup:

1. Install [LM Studio](https://lmstudio.ai) and download **Google Gemma
   E4B** (or any chat model you like).
2. Open the **Developer** tab and click **Start Server** (default address
   `http://localhost:1234`).

That's it — the app auto-detects the model. No API key, no config. If LM Studio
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
*window* open — just leave its server running, or open it around 6:30 PM and the
app will upgrade that day's report automatically.

Optional environment overrides:

```powershell
setx LM_STUDIO_URL   "http://localhost:1234/v1"   # different port/host
setx LM_STUDIO_MODEL "google/gemma-4-e4b"         # pin a specific model id
```

Open a **new** terminal after `setx` so the variables are picked up.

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
dashboard) to have it launch automatically each time you turn on your PC.

## Files

| File | Purpose |
|------|---------|
| `app.py` | Entry point — tray icon, wires everything together |
| `tracker.py` | Foreground-window sampling + idle detection |
| `classifier.py` | App → category, window title → project inference |
| `summarizer.py` | AI + rule-based daily report generation |
| `scheduler.py` | 6:30 PM auto-report + daily to-do carry-over |
| `server.py` | Flask dashboard + JSON API |
| `database.py` | SQLite storage |
| `autostart.py` | Windows login registration |
| `data/` | SQLite DB + Markdown reports (created on first run) |

## Privacy

Everything runs and stays on your machine — including the AI summary, which
uses your local LM Studio model. There are **no external network calls** at all.
"# Daily-Activity-Tracker" 
