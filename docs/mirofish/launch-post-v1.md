# Launch announcement — Daily Activity Tracker v1 (as posted publicly)

This is the announcement the solo developer posts on launch day. Agents in the simulation encounter these posts and react to them. It describes only what exists today.

---

## Reddit post (r/blender, r/vfx, r/gamedev, Indian tech and creator communities)

**Title:** I built a free time tracker for 3D artists that figures out your project from your folders — and nothing ever leaves your PC

Hi all. I'm a creative technologist from India, and I got tired of filling timesheets at the end of the day, so I built this for myself and I'm opening it up.

**What it does:**
- Runs in your tray and records which app you're in all day: Blender, Unreal, Photoshop, VS Code, your browser.
- Works out which **project** you were on from where you actually save files. If you keep work as `Projects\<Project>\Blender\…`, saving there credits that project.
- Ignores background noise. Caches, logs and other programs' files don't count as your work. Games, Netflix-style sites and game streams are kept out of your work hours.
- Tells tutorials apart from entertainment. A UE5 course you watch while working on a project counts toward it; anything else shows as "Learning: Unreal Engine".
- At 6:30 PM it writes a "what I did today" report using a **local** AI model through LM Studio. There's no cloud, no account and no telemetry.
- Also has to-dos that carry over, notes, saved research links, and a dark dashboard that re-themes to whatever Spotify is playing.

**Honest limitations:**
- Windows only for now.
- No installer yet. You run a `run.bat`, and it needs Python with a few packages.
- The AI report needs LM Studio and roughly 8 GB of RAM. Without that you get a simpler rule-based report.
- Single user. There are no team or manager features, no exports, and no integrations except Google Calendar.
- It sees window titles, not what you're doing inside Blender, so it can't tell modelling from UV work yet.
- Tutorials you watch without touching the mouse get counted as idle after 3 minutes. I'm fixing that next.

It's free. I'd love to know whether you'd use this, what's missing, and whether studios would ever want a team version.

---

## X / Twitter thread

**1/** I built a time tracker for 3D artists and devs that never sends your data anywhere. It runs locally, works out your project from your folders, and writes your daily work log with a local AI. Free, Windows. 🧵

**2/** It credits time from real file saves, not guesses. Save in `Projects\SportsCar\Blender\` → that's your project. Background caches, logs and games don't count.

**3/** It separates tutorials from Netflix. Research for a project counts toward that project; everything else shows up as "Learning: <topic>".

**4/** At 6:30 PM, Gemma running in LM Studio on your own PC writes the "what I did today" report. No cloud, no account.

**5/** Caveats: Windows only, launched from a script that needs Python, single-user, and the AI needs a decent PC. A team version is on the roadmap. Would your studio want one?
