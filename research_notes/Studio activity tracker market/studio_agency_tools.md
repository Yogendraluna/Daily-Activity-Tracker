# Studio and agency time-tracking and production-tracking tools: adjacent competitive landscape (as of October 2026)

Research date: 2026-10-13. Method: vendor pricing pages fetched directly where possible; third-party aggregators (Capterra, CostBench, Software Advice, FitGap) used only where vendor pages gave no figure, and flagged as such. Reddit was NOT reachable by the search tool (domain blocked), so r/vfx, r/gamedev, r/blender sentiment is not directly evidenced; community evidence below comes from the Flow Production Tracking (ShotGrid) forum, ftrack forum, marketplace listings, and trade/vendor articles.

Classification labels used: DIRECT COMPETITOR (overlaps auto-capture + project attribution), ADJACENT (solves a neighbouring problem, studios may use instead), INTEGRATION PARTNER (system of record the tracker could feed or read from).

## Q0. What tools exist, and how do they compare (what each does, entry method, manager/billing features, integrations, pricing, platforms, target)

### Takeaway
The market splits cleanly: production trackers (Flow PT, ftrack, Kitsu) capture time only through manual per-task logging, agency PSA tools (Harvest, Toggl, Productive, Float, etc.) capture time through timers/timesheets with strong billing but no knowledge of shots or DCC apps, and artist-level auto-trackers exist only as cheap, single-user, per-app Blender/Houdini/Unreal add-ons with no team or billing layer. No product combines auto-capture, shot/asset attribution and team/billing.

### Cited Findings

#### Group 1: Production trackers

- **Autodesk Flow Production Tracking (formerly ShotGrid/Shotgun)**. Label: INTEGRATION PARTNER (system of record) / adjacent.
  - Time entry: manual. Artists log time against a Task; it is summed into a `Time Logged` field and compared with `Bid Days` via `Time Logged - % of Bid` and `Time Logged - Over/Under Bid`, out of the box. — [ShotGrid community, "Time Tracking" (Jan 2020)](https://community.shotgridsoftware.com/t/time-tracking/4615)
  - Per-shot/asset time requires enabling Shots/Assets as link options on the TimeLog entity (site-wide) plus query fields; one user needed a custom query "Link > Task > Link is Current Shot" to sum per asset. — [ShotGrid community, "Timelog tracking from Shot or Asset" (Mar 2020)](https://community.shotgridsoftware.com/t/timelog-tracking-from-shot-or-asset/7786)
  - Default unit is days, switchable to hours in Site Preferences; stored internally in minutes. — [ShotGrid community](https://community.shotgridsoftware.com/t/time-tracking/4615)
  - Pricing: Autodesk's own page returns unrendered template placeholders ("{{price.SGSUB.1year}}"), so no official figure was obtainable. Software Advice lists about $45 per user per month; Capterra US shows "Contact vendor" while regional Capterra pages show US$45 and one search snippet cited $7.91 (conflicting, treat as unreliable). — [Software Advice](https://www.softwareadvice.com/project-management/shotgrid-profile/), [Capterra](https://capterra.com/p/150447/Shotgun/)
  - Autodesk subscription terms: installable on up to three devices, only the named user can sign in at one time. — search summary of [Autodesk product pages](https://www.autodesk.com/in/products/shotgrid/overview) (page itself returned 403 to fetch; per-search snippet only)
  - India: Autodesk operates an India product page (autodesk.com/in/products/shotgrid), but no INR price was visible. — [Autodesk India](https://www.autodesk.com/in/products/shotgrid/overview)
  - Capterra: 4.3 rating from 9 reviews; ease of use 3.7; one reviewer says because everything is tweakable the basic version is not always suitable for basic needs. — [Capterra reviews](https://www.capterra.com/p/150447/Shotgun/reviews/)
  - Target: animation/VFX/game studios of all sizes; heavy customisation expected (event daemons, webhooks). — [ShotGrid community, Time log abilities (Jan 2022)](https://community.shotgridsoftware.com/t/time-log-abilities/14446)
  - Note: "Autodesk Flow Studio" is a different product (AI character-replacement tool, formerly Wonder Studio; Free/Lite $10/Standard $45/Pro $95 per month); do not confuse with Flow Production Tracking. — [Digital Production, Aug 2025](https://digitalproduction.com/2025/08/13/flow-studio-prices-drop-tiers-multiply-features-shift)

- **ftrack (ftrack Studio / Review)**. Label: INTEGRATION PARTNER / adjacent.
  - Pricing (vendor page): Review $10 per user/month annual, $15 monthly; Studio $25 annual, $30 monthly (planning, scheduling, tracking, review, project reports, API); Enterprise contact sales (optional self-hosting, SSO); Review Pro add-on $120 per workspace/month annual; unlimited external clients free; 14-day Studio trial. USD. — [ftrack pricing](https://www.ftrack.com/en/pricing)
  - The pricing page does not mention time logging or timesheets by name; the help center says artists start timers from a clock icon in the web app against an assigned task, and the getting-started guide recommends comparing bid estimates to logged time. — [ftrack Studio help center](https://help.ftrack-studio.backlight.co/hc/en-us/articles/13129859396375-Establish-your-Goals) (via search summary)
  - Vendor says it can "use time logs to compare bids to actuals" and has a bid-hours dashboard widget. Footer: "Ftrack is a Backlight business" (ownership has changed from the independent Swedish company; Backlight also markets it). — [ftrack creative project reports](https://www.ftrack.com/en/solutions/creative-project-reports)
  - Real-world use: Cinesite bids in Excel, imports bid hours into ftrack on award, and uses an in-house bid-vs-actual tool for hours and cost reports. — [fxguide: How Cinesite keeps on track](https://www.fxguide.com/?p=183495) (via search summary)
  - A 2016 ftrack forum thread notes the Projects report "Billable hours" column only works if tasks are planned down to hours; small studios with looser tasks asked for a total-budget attribute. Manager editing of other people's logs was a long-standing request (2018 reply: no native support). — [ftrack forum](https://forum.ftrack.com/topic/710-total-time-budget-for-a-project) (via search summary)
  - Platforms: web SaaS, Windows/macOS/Linux DCC integrations via Connect (not verified in this pass).

- **Kitsu by CGWire**. Label: INTEGRATION PARTNER (best-fit for small studios) / adjacent.
  - Pricing (EUR, per user per month, billed annually): Agency €20 (1-20 users, 100GB), Production €30 (1-100 users, 3TB), Studio €35 (1-300 users, 10TB), Enterprise custom (on-prem, SSO). Yearly saves 20% over monthly; 2-week trial; schools €3,999/year for up to 100 students. Self-hosting only via Enterprise (the open-source GPL version still exists on GitHub per 2019 coverage). Vendor page has an internal inconsistency in its calculator. — [CGWire pricing](https://www.cg-wire.com/pricing); open-source: [CGPress, Feb 2019 (historical)](https://cgpress.org/archives/kitsu-new-production-tracking-software.html)
  - Time entry: manual. Artists adjust per-task time in a My Tasks > Timesheets tab; admins can restrict edits to recent dates. Timesheet views by day/week/month/year, hours or man-days (8h default), CSV export, raw `time-spents.csv` admin-only. No documented approval workflow. — [Kitsu docs mirror (community-hosted, not official)](https://mintlify.wiki/cgwire/kitsu/planning/timesheets)
  - Estimates per task compared with actual time per shot/asset; CGWire states this helps identify entities that are too costly. Kitsu does not store salary data "for privacy reasons"; costing is done by exporting time and applying rates elsewhere. — [Kitsu budgeting guide (community-hosted)](https://www.mintlify.com/cgwire/kitsu/guides/producer/budgeting), [CGWire for shorts](https://www.cg-wire.com/for-shorts)
  - Target: animation studios, shorts, commercials, VFX, games; Agency tier explicitly for "shorts, commercials, light productions". — [CGWire pricing](https://www.cg-wire.com/pricing)
  - Open API plus DCC integrations (Blender, Maya, etc. via Zou/Kitsu publisher) are the natural hook for an external tracker; not verified in this pass.

- **Prism Pipeline**. Label: INTEGRATION PARTNER (pipeline layer, not a time tracker).
  - Free open-source (MIT) pipeline for animation/VFX: scene file management, data exchange, playblasts, render automation; supports 3ds Max, Blender, Houdini, Maya, Nuke; v2.0 added Unreal and ZBrush, and some add-ons (USD, Unreal, ZBrush) are paid. Integrates with Shotgun and reportedly ftrack. No built-in time tracking was found. — [CG Channel](https://www.cgchannel.com/?p=93684), [80.lv](https://80.lv/articles/free-vfx-animation-pipeline-tool-prism-now-supports-openusd), [Logik forum thread (pre-2.0, dated)](https://forum.logik.tv/t/prism-pipeline-animation-and-vfx-pipeline/8872)
  - Prism pricing page returned HTTP 429 during this research; current paid-plugin pricing not confirmed.
  - Relevance: Prism writes versioned scene files to a structured project folder, which makes path-derived project/shot inference plausible. (Inference.)

#### Group 2: Agency time-billing and resource planning (all manual/timer; none know about shots or DCC state)

- **Harvest**. Label: ADJACENT (billing system studios already use; possible export target).
  - Free 1 seat/2 projects; Teams $9 per seat/month annual ($11 monthly); Enterprise $14 annual ($17.50 monthly) adds profitability reporting, timesheet approval, SSO, required notes; USD; 30-day trial; Mac and iOS apps on free tier. — [Harvest pricing](https://www.getharvest.com/pricing)
  - Entry: timers and timesheets, invoicing, expenses, estimates, billable and cost rates.
- **Toggl Track**. Label: ADJACENT / closest generic competitor (has auto-tracker features).
  - Free; Starter $9 annual/$12 monthly; Premium $16/$24 (profitability, approvals, SSO); Enterprise custom; add-ons Time Off Pro $2, Capacity $5/$6. Page lists desktop activity tracking, calendar auto-tracking, browser extension, keyword triggers, idle detection but does not clearly say which plans include them. Currency not labelled (likely USD). — [Toggl pricing](https://toggl.com/track/pricing/)
- **Clockify (CAKE.com)**. Label: ADJACENT (cheapest, includes "auto tracker").
  - Free (up to 5 users per table; FAQ says invite 4); Basic $3.99/$4.99, Standard $5.49/$6.99 (approvals), Pro $7.99/$9.99 (GPS, scheduling, activity monitoring), Enterprise $11.99/$14.99; per seat/month annual/monthly. Auto tracker "automatically tracks time spent on apps and websites, visible only to the user" on all plans. Page says prices are localised to visitor's country but only showed US. — [Clockify pricing](https://clockify.me/pricing)
- **Everhour**. Label: ADJACENT.
  - Free up to 5 seats; Team $8.50 per seat/month annual, minimum 5 seats; Custom 50+ seats. Time tracking, budgets/alerts, scheduling, invoicing, expenses, screenshots tracking, Mac desktop app, browser extension, 40+ integrations (Asana, ClickUp, GitHub, Linear, Jira, Trello, Monday, Notion). 15% annual discount. Markets video-production and creative-industry time-tracking pages. — [Everhour pricing](https://everhour.com/pricing), [Everhour for video production](https://everhour.com/time-tracking/time-tracking-software-for-video-production)
- **Productive.io**. Label: ADJACENT (agency-focused PSA; the strongest agency competitor on budgets/profitability).
  - Essential $10 monthly-billing (yearly figures inconsistent on page: $9 or $12), Professional $25 monthly ($24 or $25 yearly), Ultimate custom. Budgeting, resource planning, time tracking, expenses in all tiers; approvals/rate cards/invoicing integrations in Professional; "AI time tracking" not in Essential; "Advanced time tracking" and revenue forecasting in Ultimate. Page text truncated; verify live. — [Productive pricing](https://www.productive.io/pricing/)
- **Float**. Label: ADJACENT (resource scheduling).
  - Starter $7 per scheduled person/month (scheduling, capacity, time off); Pro $12 adds time tracking, rate cards, cost estimation, SSO; Enterprise custom; 30-day Pro trial; free guests. Integrations: Google/Outlook calendar, Slack, Zapier, API. — [Float pricing](https://float.com/pricing)
- **Paymo**. Label: ADJACENT.
  - Free 1 user/2 projects; Solo $5.90 (then $9.90); Plus $10.90/user (then $15.90); Pro $16.90/user (then $23.90) with Gantt, workload, timesheet approvals; monthly billing; annual discount up to 40%; promo for accounts created after Sept 25, 2026. Plus tier includes proofing and project profitability. Desktop and mobile apps. — [Paymo pricing](https://www.paymoapp.com/pricing/)
- **Scoro**. Label: ADJACENT (heavier PSA).
  - Per user/month, monthly billing, EUR/USD/GBP: Time-billing €15/$17/£13; Projects & Resources and Quote-to-Cash €25/$29/£22; End-to-end €52/$57/£43; minimum 5 seats; 13-17% annual discount; 14-day trial. — [Scoro pricing](https://www.scoro.com/pricing/)
- **Teamwork.com**. Label: ADJACENT.
  - Free (5 users, 5 projects, log time only); Basics $9.99 (min 3 seats, billable time tracking); Accelerate $24.99 (min 5 seats, client invoicing, time budgets, retainers); Optimize and Enterprise custom; billed annually; 14-day trial. — [Teamwork pricing](https://www.teamwork.com/pricing/)
- **Workamajig**. Label: ADJACENT (full agency ERP; too heavy for 2-50 person studios).
  - No published price. Third-party: roughly $37-$50 per user/month falling with team size, no free trial. — [Capterra](https://www.capterra.com/p/10533/Workamajig/), [CostBench](https://costbench.com/software/agency-project-management/workamajig/) (aggregator estimates; unverified)
- **Function Point**. Label: ADJACENT.
  - No published price. Third-party 2026 listings: about $52-$68 per user/month; 2023 review listed $38-$45; implementation fees possible. — [Capterra](https://capterra.com/p/64490/Function-Point/), [CostBench](https://costbench.com/software/agency-project-management/function-point/), [project-management.com (2023)](https://project-management.com/function-point-software-review/) (aggregators; unverified; sources disagree)
- **Accelo**. Label: ADJACENT.
  - No published price; third-party estimates of $39-$90 per user/month, 3-5 seat minimum; unconfirmed. — [CostBench](https://costbench.com/software/agency-project-management/accelo/), [Capterra UK](https://www.capterra.co.uk/software/135686/accelo)

#### Auto-capture generalists (not requested by name, but the real direct overlap with an app/window/URL tracker)

- **Clockk** — DIRECT COMPETITOR (closest creative-targeted one). "AI-powered time tracking for artists and designers who work in Blender", runs in the background, groups entries by project and client for reports/invoicing, no start/stop. Pricing (two figures per tier, labels unclear): Insight $12/$8, Studio $18/$15 (project budgets, team timesheet reports, FreshBooks integration; QuickBooks and Clio listed as upcoming), Agency $24/$20 (SSO, full API); free trial then a limited free Express plan. Page does not state how Blender capture works (plugin vs desktop app) or OS support. — [Clockk Blender page](https://clockk.com/supported-apps/blender), [Clockk pricing](https://clockk.com/pricing)
- **Timely (Memory)** — ADJACENT. Starter $9 annual/$11 monthly (up to 5 users), Premium $16/$20 (up to 50), Unlimited $22/$28; no free plan; 14-day trial. — [Digital Project Manager review](https://thedigitalprojectmanager.com/tools/timely-review/), [CostBench](https://costbench.com/software/time-tracking/timely/) (aggregators)
- **Rize** — ADJACENT. Mac and Windows; AI categorisation; vendor pages conflict (Basic $9.99 vs $12.99; Team $19.99-$39.99 per seat, 2-seat minimum). — [Rize](https://www.rize.io/blog/best-automated-time-tracking-software), [Rize for AI](https://rize.io/for-ai)
- **Hubstaff** — ADJACENT (employee-monitoring orientation, screenshots, payroll). About $4.99-$25 per user/month per aggregator; 2-seat minimum; add-ons raise cost. — [Hubstaff pricing guide](https://hubstaff.com/hubstaff-pricing-guide), [CostBench](https://costbench.com/software/time-tracking/hubstaff/free-plan/) (aggregators; sources conflict on free plan)
- **ActivityWatch** — ADJACENT (open-source, local-first, MPL-2.0; Windows/macOS/Linux/Android; no team dashboard or billing). Closest philosophical match to a local-first tracker. — [ActivityWatch](https://activitywatch.net/)

#### Group 3: Creative-app-level trackers and plugins

- **WakaTime Blender plugin** — ADJACENT (developer-oriented but works in Blender). Open-source plugin installed from GitHub zip, API key entered via F3 "WakaTime API Key"; reports per project, file, OS, etc.; WakaTime markets Blender invoicing ("automatically detects your projects and how long you worked"). No pricing on the pages fetched. Cloud dashboard, so data leaves the machine (WakaTime is a hosted service). — [WakaTime Blender](https://wakatime.com/blender), [WakaTime Blender invoicing](https://wakatime.com/blender-invoicing)
- **Time & Click Tracker (Salman Naseem; Superhive, Blender Market, Skillshare)** — DIRECT COMPETITOR (in-app, single-user). $5. Starts when Blender opens; active time, idle time, clicks, key presses (counts only, never which keys), focus score, break reminders, optional viewport timer, session history up to 60; auto-pause on idle (default 10s); totals saved inside the .blend file; CSV/TXT export. 90+ sales, 2 ratings. Requirements page inconsistent (4.2+ vs 2.93-5.2); v1.4 added Blender 5 support. — [Superhive listing](https://superhivemarket.com/products/time-click-tracker-monitors-and-records-blender)
- **Time Tracker (Aksiom; Blender Market/Superhive)** — in-app, single-user. Session/project/all-time totals, stopwatch, active time from keyboard and mouse button events, GPL, Blender 4.0+/5.0. — [Superhive](https://superhivemarket.com/products/timer-tracker-addon)
- **Time Tracker (Jeremy G.; Superhive)** — $5.99; active, AFK and render time, project leaderboard. — [Superhive](https://superhivemarket.com/products/time-tracker--project--render-time-for-blender) (via search summary)
- **TimeMe (Nikita Akimov)** — total, work, active and render time, saved to .blend; unsaved sessions lose time. — [Superhive](https://superhivemarket.com/products/timeme)
- **Freelancer Stopwatch (UpSkill Community)** — CSV export for invoicing, shows earnings from hourly rate. — [Superhive](https://superhivemarket.com/products/freelancer-stopwatch)
- **Task Time Tracker (rfarencibia)** — per-task manual start/stop. — [Superhive](https://superhivemarket.com/products/task-time-tracker)
- **elektree Time Tracker (Gumroad, free)** — automatic by editor mode, projects, optional jsonbin.io sync, idle not counted. — [Gumroad](https://elektree.gumroad.com/l/time-tracker-blender-addon)
- **Houdini Time Tracker (Ko-fi listing)** — per-.hip-project logging, separates sim/render time, idle moved to "break". Listing not fetchable (403); details from search summary only. — [Ko-fi](https://ko-fi.com/s/44583d8168)
- **Toggl Track Connect for Unreal Engine (Fab, third-party, not affiliated with Toggl)** — starts/stops Toggl entries when editor opens/closes, per project, needs Toggl API key. Listing returned 403 to fetch; details from search summary only. — [Fab listing](https://www.fab.com/listings/ad2f7d17-b184-40e4-aca4-507a7e4b4eb1)
- **"VFX Time Tracker" (Bournemouth University MSc 2025 project, not a commercial product)** — Maya and Blender via Python APIs, Flask + SQLite backend, Tkinter artist app, web manager dashboard with CSV export, idle detection by background thread. Stated motivation: manual logs "frequently unreliable". Does not document shot/task mapping or production-tracker integration; no empirical results reported. — [Bournemouth MSc project page](https://nccastaff.bournemouth.ac.uk/jmacey/MastersProject/MSc25/10/)
- No dedicated Maya, Photoshop or Krita commercial auto-trackers were surfaced by search (absence of evidence, not proof). Generic desktop auto-trackers (ActivityWatch, Clockk, Rize, Timely, Clockify auto tracker) are what artists in those apps would use.

### Inferences
- The only products that capture time automatically inside a creative app are single-user Blender/Houdini add-ons costing about $0-6 one-time; none has a team dashboard, accounts, billing or shot attribution. This puts a team-capable product in an unserved gap, but also means the in-app Blender plugin alone has low willingness-to-pay as a stand-alone feature.
- Clockk is the one commercial competitor that explicitly combines auto-capture, creative-app focus (Blender), project/client grouping, team timesheets and billing integrations. It is the benchmark to study for positioning (pricing $8-$24 per user/month depending on labelling).
- Kitsu Agency (€20 per user/month, 1-20 users) and ftrack Studio ($25-$30) price at roughly the same level as agency tools (Harvest $9-$14, Toggl $9-$16, Productive $10-$25), so a studio-focused tracker priced at roughly $5-15 per seat would sit below production trackers.
- Production trackers are systems of record for tasks/bids; a tracker that reads or writes `TimeLog` entities (Flow PT, ftrack, Kitsu API) is more plausible as a complement than a replacement. (Inference: API availability stated for ftrack Studio and Kitsu; Flow PT has an API per community threads referencing webhooks/event daemon.)

### Gaps
- Official Autodesk Flow Production Tracking price (page shows placeholders; aggregators conflict: $45 vs $7.91 vs contact vendor).
- Whether Blender/Maya/Houdini/Unreal DCC integrations for Flow PT, ftrack and Kitsu include any time-logging UI in-app (e.g., Toolkit "log time" actions). Not verified.
- Prism Pipeline pricing and any time-tracking plugin (pricing page rate-limited).
- Verified pricing for Workamajig, Function Point, Accelo (no public pricing; aggregator estimates only).
- Harvest/Toggl/Clockify/Productive official integrations with Blender/Maya/Houdini: none surfaced; not exhaustively searched.
- Clockk's capture mechanism (plugin vs desktop agent) and OS support: not stated on the pages fetched.
- Several fetches blocked (403) so Fab, Ko-fi and Autodesk product pages rely on search summaries.

## Q1. How do small creative studios actually log time today, and what do artists complain about?

### Takeaway
Production studios overwhelmingly log time manually per task in their production tracker (or in Excel), and agencies use timers/timesheets; automatic capture is rare. Documented complaints centre on forgetting, per-shot granularity (a compositor touching 10-15 shots a day), interruption of flow, and inaccurate data. Direct Reddit/BlenderArtists/Polycount sentiment could not be retrieved.

### Cited Findings
- A ShotGrid supervisor described a compositor changing 10-15 shots a day, each with its own task, making per-task logging tedious and asking for a way to split a day's hours across marked tasks automatically. — [ShotGrid community, Time log abilities / related thread](https://community.shotgridsoftware.com/t/time-log-abilities/14446) (the request set in that thread: limit logging to a recent window, block logging for others, cap hours, calendar monthly summary; the 10-15 shots quote comes from a search summary of the ShotGrid community "Batch time log reporting"/related thread, [link](https://community.shotgridsoftware.com/t/batch-time-log-reporting/9383))
- A studio admin moving to ShotGrid wanted to limit time logs to the last 5 days, stop artists logging time for others (a web-UI permissions gap staff called "definitely seems like a bug"), and cap hours; answers were webhooks/event daemons and an open-source desktop timecard app on GitHub. — [ShotGrid community, Jan 2022](https://community.shotgridsoftware.com/t/time-log-abilities/14446)
- Admins ask how to filter for artists with missing time logs ("Artist is forget the timelog", Apr 2022; no solution given) and there are related threads titled "Shotgun Time Logs - Filter Artists With Missing Logs". — [ShotGrid community](https://community.shotgridsoftware.com/t/artist-is-forget-the-timelog/15281)
- Artists complained that timelogs defaulting to days make partial days awkward. — [ShotGrid community, hours vs days thread](https://community.shotgridsoftware.com/t/time-logs-how-do-i-log-time-in-hours-instead-of-days/3888)
- 7CGI (3D rendering studio): artists first logged start/end times in Excel and billable time ended up missing or wrong; artists said interruptions in flow made timesheets a nuisance. Vendor-published case study (TimeCamp), so treat as marketing. — [TimeCamp customer story](https://timecamp.com/customer-stories/7cgi)
- It's Nice That (4 Apr 2024, Lucy Bourton): timesheets are hated by creatives; creativity doesn't fit hourly blocks; hidden work like inspiration browsing goes uncounted; enforcement examples include locking staff out of computers over incomplete sheets; one operations manager called sheets full of inaccurate information; alternatives are project/milestone pricing and sample-based tracking of a subset of projects. — [It's Nice That](https://www.itsnicethat.com/articles/pov-is-it-time-to-rethink-timesheets-creative-industry-insights-040424)
- Allfred (agency software vendor) lists the usual objections: restrictive, interrupts concentration, rewards hours over quality. — [Allfred blog, Nov 2023](https://allfred.io/blog/why-do-creatives-hate-time-tracking-and-what-to-do-about-it-in-your-agency) (vendor blog)
- A 2019 Upwork thread: a 3D modeler's tracker stopped taking screenshots during multi-hour renders, so those hours went uncounted; replies suggested fixed-price contracts. — [Upwork community](https://community.upwork.com/t5/Freelancers/Time-tracker-is-missing-hours-screen-shots/m-p/571250) (via search summary)
- A 2012 Creative Cow thread: an After Effects user liked an always-running tracker without manual start/stop. — [Creative Cow](https://creativecow.net/?p=152210) (via search summary; old)
- Bournemouth MSc project states manual logs in VFX are "frequently unreliable and fail to capture the nuances of a creative workflow" and link to pay disparities and weak project management. — [Bournemouth MSc project](https://nccastaff.bournemouth.ac.uk/jmacey/MastersProject/MSc25/10/)
- The Blender add-on marketplace has multiple $0-$6 time trackers aimed at freelancers (CSV export, hourly rate earnings), indicating self-serve demand at the individual level. — [Superhive Freelancer Stopwatch](https://superhivemarket.com/products/freelancer-stopwatch)

### Inferences
- Render/sim/idle-heavy periods are a recurring accuracy failure for input-based trackers (Upwork render case; Houdini and Blender add-ons explicitly add render/sim time buckets), so a product needs a policy for long renders (e.g., count when a render process is running).
- "Forgetting" and "per-shot granularity" are the two quantified pain points in production-tracker communities, and both are exactly what path/title-based inference and in-DCC detection would address.

### Gaps
- No direct Reddit (r/vfx, r/gamedev, r/blender, r/agency, r/freelance), BlenderArtists, CGSociety, Polycount or Hacker News evidence: the search tool blocks reddit.com and the other forum searches returned no relevant threads. Sentiment above is from tracker forums, trade press and vendor blogs.
- No survey data on the share of small studios using each method (manual vs timer vs automatic).
- Kitsu/ftrack community complaint threads beyond the ftrack forum items cited were not found.

## Q2. What do studio owners need from time data (client billing, bid-vs-actual, utilisation, payroll, artist privacy)?

### Takeaway
Owners most clearly need bid-vs-actual per task/shot/asset (the headline feature of ftrack, Flow PT and Kitsu) and client billing/profitability (the headline of agency tools). Privacy is addressed by design choices in vendors (Kitsu stores no salary data; Clockify's auto tracker is user-visible only), but no source in this pass measured artist surveillance concerns directly.

### Cited Findings
- Bid vs actual is the central production-tracker use case: Flow PT `Time Logged - % of Bid` and `Over/Under Bid`; ftrack "compare bids to actuals" and bid-hours widget; Kitsu estimates vs actual per task and per shot/asset. — [ShotGrid community](https://community.shotgridsoftware.com/t/time-tracking/4615), [ftrack](https://www.ftrack.com/en/solutions/creative-project-reports), [CGWire for shorts](https://www.cg-wire.com/for-shorts)
- A ShotGrid user needed per-asset actuals to compare against a bid broken down by asset and had to build a custom query field to do it. — [ShotGrid community, Mar 2020](https://community.shotgridsoftware.com/t/timelog-tracking-from-shot-or-asset/7786)
- Cartoon Brew's bidding explainer: shots can change dramatically during production while bids don't, leaving studios unprofitable when costs exceed bids; hence the need to track actuals per shot. — [Cartoon Brew](https://www.cartoonbrew.com/vfx/de-mystifying-vfx-bidding-and-budgeting-an-insiders-view-into-the-process-165946.html) (via search summary)
- Kitsu lists common causes of bid variance: optimistic estimates, scope creep, technical challenges, artist inexperience, unclear requirements. — [Kitsu budgeting guide (community-hosted)](https://www.mintlify.com/cgwire/kitsu/guides/producer/budgeting)
- Client billing/profitability features sit in agency tools: Harvest Enterprise profitability reporting and timesheet approval; Toggl Premium labor cost and profitability reports; Productive budgets, rate cards, approvals; Float rate cards and cost estimation (Pro); Paymo project profitability (Plus); Teamwork client invoicing from logged time (Accelerate). — [Harvest](https://www.getharvest.com/pricing), [Toggl](https://toggl.com/track/pricing/), [Productive](https://www.productive.io/pricing/), [Float](https://float.com/pricing), [Paymo](https://www.paymoapp.com/pricing/), [Teamwork](https://www.teamwork.com/pricing/)
- Utilisation/capacity: Float (scheduling, capacity, time off), Toggl Capacity add-on ($5-$6), Productive resource planning, Clockify Pro scheduling. — [Float](https://float.com/pricing), [Toggl](https://toggl.com/track/pricing/), [Productive](https://www.productive.io/pricing/), [Clockify](https://clockify.me/pricing)
- Payroll: Hubstaff positions around payroll and activity monitoring; Kitsu deliberately excludes salaries and expects export to a finance system. — [Hubstaff](https://hubstaff.com/hubstaff-pricing-guide), [Kitsu budgeting guide](https://www.mintlify.com/cgwire/kitsu/guides/producer/budgeting)
- Privacy: Clockify's auto tracker is "visible only to the user"; Clockk's Agency plan has an "admin assistant" beta that has full access to the seat-holder's tracked data (a privacy-relevant design choice); Time & Click Tracker counts keystrokes but "never records which keys you press". — [Clockify](https://clockify.me/pricing), [Clockk pricing](https://clockk.com/pricing), [Superhive](https://superhivemarket.com/products/time-click-tracker-monitors-and-records-blender)
- It's Nice That notes enforcement tactics (locking staff out, 15-minute blocks) alienate creatives and recommends sample-based tracking instead. — [It's Nice That](https://www.itsnicethat.com/articles/pov-is-it-time-to-rethink-timesheets-creative-industry-insights-040424)

### Inferences
- A privacy-forward positioning (local-first, artist-owned data, only aggregated/approved summaries shared to managers) differentiates from monitoring tools (Hubstaff, screenshots in Everhour/Clockify Pro) and fits creative culture; this is an inference, not tested with studio owners.
- Bid-vs-actual at shot/asset level requires attribution that today's agency tools cannot provide and production trackers only provide through manual logging.

### Gaps
- No interview or survey data from studio owners on priorities or willingness to pay.
- No evidence on how much artists specifically object to window-title/URL capture (as opposed to timesheets in general).
- Payroll/contractor-pay usage (freelancer hours) in small studios not researched beyond Hubstaff positioning.

## Q3. Which tools offer automatic capture from inside creative apps rather than manual entry?

### Takeaway
Only per-app add-ons do true in-app capture: several Blender add-ons (plus WakaTime's Blender plugin), a Houdini add-on, a third-party Unreal-to-Toggl plugin, and an academic Maya/Blender prototype. Desktop auto-trackers (Clockk, Timely, Rize, Clockify auto tracker, ActivityWatch) capture app/window level without in-app awareness. No evidence of in-app capture for Maya, Photoshop or Krita as commercial products.

### Cited Findings
- Blender in-app add-ons: Time & Click Tracker ($5; auto-start, idle/active, clicks/keys, per-.blend totals, CSV), Aksiom Time Tracker (GPL), Jeremy G. Time Tracker ($5.99; active/AFK/render time), TimeMe (render time), elektree (free, by editor mode), WakaTime plugin (cloud). — [Superhive Time & Click](https://superhivemarket.com/products/time-click-tracker-monitors-and-records-blender), [Superhive Aksiom](https://superhivemarket.com/products/timer-tracker-addon), [Gumroad elektree](https://elektree.gumroad.com/l/time-tracker-blender-addon), [Superhive TimeMe](https://superhivemarket.com/products/timeme), [WakaTime](https://wakatime.com/blender)
- Clockk offers auto tracking explicitly for Blender (mechanism unstated). — [Clockk](https://clockk.com/supported-apps/blender)
- Houdini Time Tracker: logs per .hip, separates sim/render, idle becomes "break" (retroactive refund of minutes). — [Ko-fi](https://ko-fi.com/s/44583d8168) (search summary)
- Unreal: Toggl Track Connect third-party plugin on Fab. — [Fab](https://www.fab.com/listings/ad2f7d17-b184-40e4-aca4-507a7e4b4eb1) (search summary)
- Maya + Blender: Bournemouth "VFX Time Tracker" prototype with idle detection, manager dashboard, CSV. — [Bournemouth](https://nccastaff.bournemouth.ac.uk/jmacey/MastersProject/MSc25/10/)
- Generic desktop auto-capture: Toggl desktop activity tracking and browser extension (plan inclusion unclear), Clockify auto tracker (app and website time, user-only visibility, all plans), Timely Memory, Rize, ActivityWatch (local, open source), Hubstaff. — [Toggl](https://toggl.com/track/pricing/), [Clockify](https://clockify.me/pricing), [Timely review](https://thedigitalprojectmanager.com/tools/timely-review/), [ActivityWatch](https://activitywatch.net/)
- Production trackers (Flow PT, ftrack, Kitsu) all rely on manual logging per documentation reviewed; no auto-capture documented. — [ShotGrid community](https://community.shotgridsoftware.com/t/time-tracking/4615), [ftrack help](https://help.ftrack-studio.backlight.co/hc/en-us/articles/13129859396375-Establish-your-Goals), [Kitsu docs mirror](https://mintlify.wiki/cgwire/kitsu/planning/timesheets)

### Inferences
- All Blender add-ons found measure "time in Blender" or "time in this .blend"; none was documented as classifying what the artist was doing (modeling, UV unwrapping, sculpting, texture paint, rendering) beyond editor mode (elektree) and render time (TimeMe, Jeremy G.). The planned activity-detection plugin would be differentiated at the feature level.
- Because several of these tools persist totals inside the .blend file, they give per-file not per-shot attribution unless file names/paths encode the shot.

### Gaps
- Details of Clockk's capture method and Houdini/Unreal tools' maintenance status (listings not fully fetched).
- Maya, 3ds Max, Nuke, Photoshop, Krita, Substance, ZBrush trackers: not exhaustively searched; nothing surfaced.
- Whether Autodesk Toolkit apps (Flow PT desktop) offer any automatic time logging: not verified.

## Q4. Where are the gaps (e.g., no tool that attributes time to shots/assets from inside DCCs)?

### Takeaway
From the evidence reviewed, no product was found that (a) captures activity automatically inside DCC apps, (b) attributes it to the correct shot/asset/task, and (c) delivers team dashboards and billing. Production trackers have (b) and (c) via manual entry; add-ons have (a) without (b)/(c); agency tools have (c) without (a)/(b). This is an absence-of-evidence finding.

### Cited Findings
- Shot/asset-level actuals in Flow PT require manual logs plus custom configuration (site-wide TimeLog link options, query fields). — [ShotGrid community](https://community.shotgridsoftware.com/t/timelog-tracking-from-shot-or-asset/7786)
- Flow PT and ftrack both require building custom validation/reporting for basic hygiene (recent-window limits, missing-log detection, bid-vs-actual beyond hour-planned tasks). — [ShotGrid community](https://community.shotgridsoftware.com/t/time-log-abilities/14446), [ftrack forum](https://forum.ftrack.com/topic/710-total-time-budget-for-a-project) (search summary)
- The Bournemouth VFX Time Tracker (the one prototype aiming at VFX pipelines) does not document how time maps to shots or tasks, nor integration with trackers. — [Bournemouth](https://nccastaff.bournemouth.ac.uk/jmacey/MastersProject/MSc25/10/)
- Clockk groups by project and client but nothing in the fetched pages mentions shot/asset-level or production-tracker integration; its listed integrations are accounting (FreshBooks, QuickBooks, Clio). — [Clockk pricing](https://clockk.com/pricing)
- Blender add-ons store totals per .blend file with CSV export only; no team layer. — [Superhive](https://superhivemarket.com/products/time-click-tracker-monitors-and-records-blender)
- Agency tools' integrations are PM/issue tools (Asana, Jira, GitHub, Trello, etc.), not DCC or production trackers. — [Everhour pricing](https://everhour.com/pricing), [Float](https://float.com/pricing)

### Inferences
- Opportunity: auto-derive shot/asset/task from file path, scene name and DCC state; push as TimeLog entries to Kitsu/Flow PT/ftrack; export to Harvest/Toggl/QuickBooks for billing. The product's existing path-derived project inference maps to this.
- Risk: the gap may exist partly because input-activity time is poor evidence for billing/bids; studios may want review/approval of auto-suggested entries (Timely's Memory requires daily review per a Rize comparison, vendor claim).
- The Windows-only, solo-built, no-accounts product is far from parity with any group-1 or group-2 tool on team features; the closer comparables are Clockk (automation) and Kitsu Agency (studio fit) for pricing and positioning.

### Gaps
- Could not exhaustively verify the absence of such a tool (e.g., enterprise in-house tools at large VFX houses are rarely public; Autodesk Toolkit apps not inspected; Ayon/OpenPype time features not checked).
- No data on the demand size for the gap.

## Q5. Typical per-seat prices and India pricing

### Takeaway
List prices cluster at about $4-$17 per seat/month for generic time trackers, $20-$35 for studio production trackers (Kitsu €20-€35, ftrack $25-$30, Flow PT about $45 unverified), and $37-$68 for full agency ERP/PSA suites (unverified). No India-specific (INR) pricing was found for any tool; Clockify says it localises prices but only a US view was retrievable.

### Cited Findings
| Tool | Cheapest paid | Typical studio tier | Notes | Source |
|---|---|---|---|---|
| Clockify | $3.99 | $5.49 - $7.99 | Annual; free up to 5 users | [Clockify](https://clockify.me/pricing) |
| Everhour | $8.50 | $8.50 | Min 5 seats; free up to 5 | [Everhour](https://everhour.com/pricing) |
| Harvest | $9 annual | $9 - $14 | Free 1 seat | [Harvest](https://www.getharvest.com/pricing) |
| Toggl Track | $9 annual | $9 - $16 | Capacity add-on $5-$6 | [Toggl](https://toggl.com/track/pricing/) |
| Float | $7 | $12 (time tracking) | Per scheduled person | [Float](https://float.com/pricing) |
| Productive | $10 | $25 | Pricing inconsistencies on page | [Productive](https://www.productive.io/pricing/) |
| Paymo | $10.90 (Plus) | $16.90 (Pro) | Intro discounts, monthly billing | [Paymo](https://www.paymoapp.com/pricing/) |
| Teamwork | $9.99 | $24.99 | Min 3-5 seats | [Teamwork](https://www.teamwork.com/pricing/) |
| Scoro | $17 monthly (time-billing) | $29 | Min 5 seats | [Scoro](https://www.scoro.com/pricing/) |
| Clockk | $8-$12 | $15-$18 (Studio) | Labelling of columns unclear | [Clockk](https://clockk.com/pricing) |
| Timely | $9 annual | $16 | 5/50/unlimited user caps | [Digital PM](https://thedigitalprojectmanager.com/tools/timely-review/) (aggregator) |
| Kitsu | €20 | €30 - €35 | Annual; per user | [CGWire](https://www.cg-wire.com/pricing) |
| ftrack | $10 (Review) | $25 - $30 (Studio) | Per user | [ftrack](https://www.ftrack.com/en/pricing) |
| Flow PT | n/a | about $45 (aggregator) | Unverified | [Software Advice](https://www.softwareadvice.com/project-management/shotgrid-profile/) |
| Workamajig | n/a | about $37-$50 | Aggregator estimate | [Capterra](https://www.capterra.com/p/10533/Workamajig/) |
| Function Point | n/a | about $52-$68 | Aggregator estimate | [Capterra](https://capterra.com/p/64490/Function-Point/) |
| Accelo | n/a | about $39-$90 | Unconfirmed estimate | [CostBench](https://costbench.com/software/agency-project-management/accelo/) |
| Blender add-ons | $0 | $5-$6 one-time | Single user | [Superhive](https://superhivemarket.com/products/time-click-tracker-monitors-and-records-blender) |
| ActivityWatch | free | free | Open source, local | [ActivityWatch](https://activitywatch.net/) |

- India: Autodesk has an India-localised product page; Capterra India (capterra.in) lists these products; no INR figures retrieved. — [Autodesk India](https://www.autodesk.com/in/products/shotgrid/overview), [Capterra India: Workamajig](https://www.capterra.in/software/10533/workamajig)
- Clockify says prices are localised by country but only the US view was available. — [Clockify](https://clockify.me/pricing)
- Scoro prices in EUR/USD/GBP only. — [Scoro](https://www.scoro.com/pricing/)

### Inferences
- A paid studio-team offering would have to land under Kitsu Agency (€20) and near Harvest/Toggl ($9-$16) to be credible; Clockify's $4-$8 and free tiers anchor the low end.
- The Indian market is unaddressed in pricing evidence; another researcher covers it.

### Gaps
- No INR or purchasing-power-adjusted pricing found for any tool.
- Official Autodesk price for Flow Production Tracking; official Workamajig, Function Point, Accelo prices.
- Several vendors show inconsistent numbers on their own pages (Productive annual prices, Toggl column labels, Clockk column labels, Paymo annual prices omitted) and the figures above should be rechecked before publication.
