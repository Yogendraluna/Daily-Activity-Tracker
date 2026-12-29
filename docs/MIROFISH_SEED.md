# Daily Activity Tracker — product and market brief

**Purpose:** seed material for a MiroFish simulation. It describes the product **as it exists on 6 November 2026**, the market around it, and the people who would react to it.

**Honesty rule for this document:** what is built and what is only planned are kept strictly separate. The simulation should react to the real product, not to the roadmap, unless a scenario says otherwise.

---

## 1. Scenarios this brief supports

Each scenario is simulated as a **launch week**: the developer's public announcement and the 7 days of discussion that follow. The exact text to paste into MiroFish is in `SIMULATION_INPUT.md`.

**Scenario A — launch as it is today.**
> How small creative studios (2–50 people) and individual creative professionals in India, the United States, the United Kingdom and the European Union react during the launch week of Daily Activity Tracker in its current state: a free, Windows-only, single-user, local-first activity tracker that writes an AI daily work report with a local language model. Who tries it, who rejects it, the most common objections, what stops studios from adopting it, how competing vendors and open-source projects respond, and whether it earns trust or suspicion on privacy.

**Scenario B — free personal edition plus a paid studio layer.**
> The launch week of a paid studio layer on top of the free personal edition. The layer would let artists review and submit their day as a timesheet, map projects to clients, mark time as billable, export CSV, and push time into Kitsu or Harvest. It would cost USD 5–10 per seat per month internationally and INR 250–400 per seat per month in India, with a one-time perpetual licence as an alternative. Which studios would buy, which features decide purchases, price acceptance in each region, and how studio owners and artists negotiate privacy.

**Scenario C — India-first versus international-first.**
> Two go-to-market plans, each simulated as its own launch week: launching first to Indian animation, VFX, gaming and design studios, versus launching first to US, UK and EU studios and agencies. Compare early uptake, willingness to pay, support burden, regulatory friction (India's DPDP Act versus GDPR, the EU AI Act and US monitoring-notice laws), and which plan builds a sustainable product.

**Scenario D — positioning test.**
> Three messages are tested with studio owners, artists and producers: (1) "Your timesheet fills itself, and nothing ever leaves your computer"; (2) "Know which shot, asset and client every hour went to, without asking artists to log time"; (3) "A private AI journal of your workday". Predict which message wins with each group, and which draws the strongest objections.

---

## 2. The product in one paragraph

Daily Activity Tracker is a desktop app for Windows that runs quietly in the system tray and records which application and window is in focus all day. It infers which project the user is working on from the real file paths they save to, under a studio-style folder structure (`<Projects root>\<Project>\<tool folder>\file`). At 6:30 PM it writes a "what I did today" work report using a **local** language model running in LM Studio on the same computer, with no cloud. It also offers to-dos that carry over to the next day, notes, saved research links and a Google Calendar view, in a dark dashboard served by a small local web server. All data stays in a SQLite file on the user's own machine. It was built by one creative technologist based in India.

---

## 3. What works today (built, tested and running)

| Area | What it does now |
|---|---|
| **Activity capture** | Records the focused app and window title the moment focus changes, using an operating-system focus hook. Detects idle and lock: a locked screen counts as away immediately, and a single break is capped so a PC left on overnight does not inflate break time. |
| **Project detection from real files** | Watches declared project folders for file saves. A save made while a *file-creating* app is focused (code editor, Blender, Unreal Engine, Photoshop, Premiere Pro, Affinity, PureRef, Notepad and others) credits that project. A project keeps its credit across window-title changes, and the credit expires 15 minutes after the app's last save. |
| **Ignores background noise** | Caches, logs, temporary files and build output written by running programs are never counted as the user's work. Browsers, AI chat apps, chat apps, video players and games can never claim a file save. |
| **Browser time classified** | Every browser page is classified from its title into research (tutorials, courses, documentation, tech and AI talks), leisure (game streams, films, series, streaming sites), YouTube channel work, AI-assistant chat, or plain browsing. Leisure is excluded from work totals. |
| **Research linked to projects** | A tutorial watched within 15 minutes of working on a project counts toward that project. Other research is shown as "Learning: \<topic\>", e.g. *Learning: Unreal Engine*. |
| **Games excluded** | Known games and games installed in Steam, Epic, GOG and other store folders are classed as leisure and excluded from work totals. |
| **AI daily report** | At 6:30 PM a local model (Gemma in LM Studio) writes a work-done list and a short summary from the day's activity and to-dos. If the model is unavailable, a rule-based report is produced instead. Reports are editable and saved as Markdown. |
| **Personal workspace** | To-dos with sub-tasks that carry over, a notes scratchpad, research links with categories and fetched page icons, and a Google Calendar plugin. |
| **Dashboard** | A local web dashboard with a day timeline, a time-by-category donut, project and file lists, a reports editor and a date picker. Its colour theme follows the album art of whatever is playing in Spotify. |
| **Reliability** | Starts automatically at login. A watchdog detects a stalled tracker. Includes a rotating log, database backups before upgrades, and 216 automated tests. |

### Measured in the builder's own use, after the attribution fix (20 Oct – 6 Nov 2026)

- **File saves wrongly credited to a non-file-creating app: 0.** Before the fix, most credits were wrong. One game session had 77 minutes credited to an unrelated code project because that project's cache was writing in the background.
- **Cache or log files counted as work: 0.**
- **Browser time:** 76% plain browsing, 17% leisure (excluded from work), 4% research, 3% YouTube channel work, under 1% AI chat.
- **Limitation seen in the data:** creative apps produced very few file saves in this period, so most of their time is still attributed from window titles rather than real paths. Research was never linked to a project in this period, because no tutorial followed a folder-verified working session within 15 minutes.

---

## 4. What it does not do yet (honest gaps)

- **Windows only.** No macOS or Linux version.
- **Single user only.** No accounts, team dashboard, manager view, roles, timesheet approval, client or rate mapping, billable flag, CSV export, or integrations with production or billing tools.
- **No installer.** It is started with a `run.bat` script that needs a Python installation with the right packages. There is no signed installer, no auto-update and no settings screen. Project folders are configured by editing a Python config file.
- **The AI report needs LM Studio and a capable PC.** That means about 8 GB of RAM for a small model. Without it, the user gets only the simpler rule-based report.
- **Browser web addresses are not captured on the builder's machine,** because a supporting package is missing. Classification works from page titles alone, which is less precise.
- **Hands-off video watching counts as idle after 3 minutes,** which undercounts tutorial time by roughly 10–15%.
- **Unattended renders are not counted as work.** A long render while the artist is away is treated as idle.
- **Inside creative apps** (modelling vs UV unwrapping vs texturing in Blender, for example) the app sees only the window title. An in-app Blender plugin was designed but deliberately parked.
- **Shot-level and asset-level attribution** (for example `SH010`, `assets/char/hero`) is not built. Attribution stops at project-folder level.

---

## 5. Roadmap (planned, not built)

In order:
1. ~~Attribution fix and research time~~ — **done**.
2. Reports that work fully without AI, plus renders and hands-off video watching counted as work instead of idle.
3. Shot and asset attribution from folder and file names.
4. The studio layer: clients, billable flag, CSV export, and **review-and-submit timesheets**. The artist reviews their day and submits it to a shared folder; a manager view rolls up the team. Raw activity never leaves the artist's machine.
5. Connectors: Kitsu first, then Harvest and Toggl.
6. "Ask your week": a local chat that answers questions about one's own tracked time, such as "How long did I spend on Project A this week?", using the local model.
7. Signed Windows installer, no Python requirement, auto-update.

Business-model leaning: keep the personal edition free, ideally open source, and charge for the studio layer.

---

## 6. The market

### 6.1 Competitors and look-alikes

**Local-first AI work journals — the closest rivals; mostly free and open source:**
- **Work-Review:** MIT licence, Windows and macOS, about 1,800 GitHub stars in seven months. It captures app, window and website, detects idle time, stores data locally and writes AI daily reports through a local model (Ollama) or a cloud model. **It already does this product's headline combination for free.**
- **Dayflow:** macOS, local AI via Ollama or LM Studio, about 7,000 stars, with a Windows version on a waitlist.
- **Screenpipe:** continuous screen and audio capture with local models. Moved from open source to a commercial licence at $25 a month, $50 per seat (Business) and $150 per seat (Enterprise).
- **Meridian:** Windows and macOS, launched May 2026. Drafts Jira and GitHub worklogs and uses a cloud model.
- **ActivityWatch:** open source, about 19,000 stars, every desktop OS, no built-in AI.

**Cloud AI timesheet tools — commercial incumbents:**
- **Timely** (Norway): AI timesheet entries, $9–22 per user per month.
- **Rize:** AI categorisation and chat paid for with credits. Team plan $29.99 per seat per month with a 2-seat minimum. It is the only one with a dedicated creative-agency offering.
- **Clockk:** AI auto-tracking for artists in Blender, a team "Studio" tier at about $15–18 per seat. **The closest creative-focused commercial rival.**
- **DeskTime:** AI summaries. The only vendor found with Indian rupee pricing (₹367 and ₹513 per user per month).
- **Timing:** macOS only.

**Automatic trackers without generative AI:**
- **Memtime** (Germany): raw timeline stays on the PC and only reviewed entries sync, €12–25 per user per month. This is the privacy pattern the planned studio layer copies.
- **ManicTime:** Windows, Mac and Linux, perpetual licence (single licence raised from $67 to $87 in June 2025), self-hosted server.
- **RescueTime**, **Toggl Track** ($9–16), **Clockify** (from $3.99, free tier), **WakaTime** (developer-focused, with a Blender plugin).

**Employee-monitoring suites — same telemetry, used by managers for oversight:**
- **Hubstaff**, **Time Doctor**, **ActivTrak** and **Insightful**: screenshots, activity levels, AI anomaly detection.
- In India: **Desklog** (Kochi; Rs 280–390 per user per month, free for 3 users), **Workstatus**, **Time Champ** ($3.9–13.9) and **EmpMonitor** ($3–6).

**Studio production trackers — where studios keep time against shots and bids, all logged manually:**
- Autodesk **Flow Production Tracking** (formerly ShotGrid; about $45 per seat)
- **ftrack** ($25–30)
- **Kitsu** by CGWire (€20–35)

**Agency time and billing tools:** **Harvest** ($9–14), **Productive**, **Float**, **Paymo**, **Everhour**, **Scoro** and **Teamwork**. All use timers and timesheets with invoicing, and none knows about shots or creative-app state.

**In-app add-ons:** Blender, Houdini and Unreal time trackers at $0–6, single-user, measuring time per file or per editor mode.

**Gone or troubled:**
- Rewind / Limitless was acquired by Meta on 5 December 2025, and the Mac app stopped capturing on 19 December 2025.
- Microsoft Recall had to be rebuilt as opt-in and encrypted after a privacy backlash, and some organisations still block it.

**The gap no product fills:** no product was found that (a) captures work automatically inside creative applications, (b) attributes it to the right shot, asset or task, and (c) delivers team dashboards and billing. Production trackers do (b) and (c) manually, add-ons do (a) alone, and agency tools do (c) alone.

### 6.2 Market facts

**Overall:** the time-tracking software market is about **$6.1 billion in 2025**, growing about **14% a year** (Grand View Research). Estimates for the employee-monitoring market disagree by about 40 times.

**India:**
- Windows has **76–82%** of desktop usage.
- The AVGC-XR sector (animation, VFX, gaming, comics, extended reality) has about **260,000 professionals** and **4,000+** gaming studios and VFX facilities.
- Animation and VFX revenue grew only **about 2% in 2025** after a fall in 2024, so studios are cost-conscious.
- Maharashtra's AVGC-XR policy commits **Rs 3,268 crore**.
- The **DPDP Rules** were notified on 13 November 2025, with employee-data duties starting around **May 2027**. Lawyers disagree on whether employee monitoring needs consent.
- **GST** is 18%. Recurring card and UPI debits up to **Rs 15,000** need no extra authentication.
- Local price anchors are **Rs 250–400 per seat per month**, with free plans for 3 users common.
- Every Indian competitor found is a manager-facing cloud monitoring tool. **None targets creative studios or local-first use.**

**International:**
- The UK has **268,080** creative businesses, **93%** of them with fewer than 10 staff.
- Europe has about **6,600** game studios. There are about **2,450** VFX and animation studios worldwide, and the sector is cyclical.
- macOS has about **27%** of US desktops and dominates design agencies. VFX studios run mainly on Linux, and games are about **95%** Windows.
- A team edition would trigger:
  - **GDPR:** a data-protection impact assessment and the least-intrusive principle.
  - **Germany:** works-council approval for any tool capable of monitoring.
  - **New York, Connecticut and Delaware:** monitoring-notice laws.
  - **The EU AI Act:** AI that evaluates workers' behaviour is high-risk, provisionally from December 2027. Keeping the AI report worker-facing avoids this.
- Buyers expect SOC 2 or a security questionnaire, SSO at enterprise tiers, and signed installers.

**Distribution constraint for the builder:** Microsoft's cheap code-signing service is open to individual developers only in the US and Canada. A solo Indian developer needs an OV certificate (about $150–300 a year) or the Microsoft Store.

---

## 7. People who would react (personas for the simulation)

Each persona is a type of person, not a real individual.

1. **Solo 3D freelancer, Mumbai.**
   - Works in Blender and Substance on Windows with a strong GPU, and bills Indian and overseas clients by the hour.
   - Wants proof of hours for clients without manual timesheets.
   - Price-sensitive; prefers free tools or one-time purchases.
   - Worries about losing billable render time.

2. **Studio owner, 12-person animation studio, Pune.**
   - Uses Kitsu for shots and Excel for payroll.
   - Wants to know where hours went per client and per shot, to quote better.
   - Budget of about Rs 300 per seat per month.
   - Worried about artist backlash if a tracker looks like surveillance, and about DPDP obligations.

3. **Junior VFX compositor, Hyderabad.**
   - Touches 10–15 shots a day and forgets to log time.
   - Distrusts any tool that can be read by managers.
   - Would accept automatic capture only if they review what is submitted.

4. **Production coordinator, mid-size VFX house, London.**
   - Lives in ftrack and Flow Production Tracking.
   - Chases artists for missing time logs every week.
   - Needs data inside the production tracker, not another dashboard.
   - The pipeline runs on Linux.

5. **Operations manager, 25-person design and digital agency, London.**
   - Team is mostly on Mac. Bills through Harvest and Xero.
   - Requires a security questionnaire and GDPR documentation from any vendor.

6. **Indie game developer, Bengaluru.**
   - Works in Unreal Engine and VS Code, and watches many tutorials.
   - Wants to see where learning time goes versus building time.
   - Likes open-source and privacy-first tools.

7. **Technical artist, Germany.**
   - Codes tools for a 40-person game studio.
   - Knows a monitoring tool needs works-council approval.
   - Evaluates whether "data never leaves the machine" is verifiable, e.g. whether it is open source.

8. **IT administrator, mixed studio.**
   - Needs a signed installer, silent deployment and auto-update.
   - Rejects anything that requires installing Python by hand.

9. **Data-protection officer, EU agency.** Asks:
   - What is collected?
   - Is there a lawful basis?
   - Is AI evaluating staff?
   - Where is the data stored?

10. **Rize product manager.** Competing cloud AI tracker with a creative-agency page. Watches for privacy-first challengers.

11. **Clockk founder.** Already sells Blender auto-tracking to artists, so has the most direct overlap.

12. **Work-Review maintainer.** A free MIT project with the same headline features. Could add studio features or ignore the newcomer.

13. **Tech and productivity YouTuber, India.** Reviews productivity apps for creators. Cares about the setup experience and how good the dashboard looks.

14. **Freelance motion designer, US.** Uses Mac and After Effects, so cannot use a Windows-only tool at all.

---

## 8. Strengths and weaknesses, plainly

**Strengths:**
- Real privacy by architecture: data and AI both stay on the machine.
- Project attribution from the studio's own folder structure.
- Research and learning time separated from entertainment.
- Correctly ignores background programs and games.
- A polished dashboard.
- Built by someone inside the target industry.

**Weaknesses:**
- The personal "private AI journal" is close to a commodity; free open-source tools already do it.
- No team layer, which is what studios pay for.
- Windows only.
- Hard to install.
- The AI needs a capable PC.
- No shot or asset granularity yet.
- A solo developer means a support and trust risk for buyers.

**Open questions the simulation should answer:**
- Will small studios pay for automatic attribution at all, or only for billing integrations?
- Is "nothing leaves your computer" a winning message, or does it confuse buyers who expect a cloud dashboard?
- Does an India-first launch work given low price anchors and slow sector growth?
- Can a free open-source personal edition build enough trust and community to sell a studio layer later?
- Which single feature would most change studio adoption: review-and-submit timesheets, the Kitsu connector, shot-level attribution, or an installer?

---

## 9. Glossary

- **Attribution:** deciding which project a stretch of time belongs to.
- **File-creating app:** an app allowed to claim a file save (editors, Blender, Unreal, Photoshop and similar), as opposed to browsers, chat apps, video players and games.
- **Carry:** an app keeping its last project across window-title changes until 15 minutes after its last save.
- **Research / Learning:** tutorial, course, documentation or tech-talk time. "Research" is linked to a project; "Learning" is shown under a topic.
- **Local-first:** all data and AI processing stay on the user's own computer.
- **Studio layer:** the planned paid team features (review-and-submit timesheets, clients, billable flag, exports, connectors).
- **DCC:** digital content creation software, such as Blender, Maya, Houdini, Unreal Engine or Photoshop.
