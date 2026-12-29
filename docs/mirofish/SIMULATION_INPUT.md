# MiroFish simulation input — Daily Activity Tracker

How to run the simulations, and exactly what to type into each field. Written against the MiroFish source code (its inputs and its limits).

---

## How MiroFish works, and why the inputs look like this

- **Inputs:**
  - **seed files** (`.md`, `.txt`, `.pdf`, up to 50 MB in total);
  - a **simulation requirement** (required, free text);
  - a **project name**.
- **What it simulates:** a social-media reaction, on a Twitter-like and a Reddit-like platform (both on by default). Agents are generated from the people and organisations described in the seed files. Each agent gets a stance (supportive, opposing, neutral or observer) and an activity level, and they post, reply and argue.
- **Time span:** MiroFish's own AI plans the schedule from the requirement, between **24 and 168 simulated hours** (1–7 days), in rounds of 30–120 minutes, usually 60. **It cannot simulate months.** So each run here is a **launch week**: the developer posts the announcement, the market reacts, and the report agent extrapolates adoption from that discussion.
- **After the run:**
  - Step 4 writes a prediction report.
  - In Step 5 you can **chat with any agent**, send **survey questions** to many agents at once, and question the report agent.
- **Cost warning:** every active agent makes a model call each round, so long runs with many agents spend real money on your model provider and Zep Cloud. **Do a short pilot first** (see the run plan).

---

## Files to upload per run

| File | Upload when |
|---|---|
| `docs/MIROFISH_SEED.md` | **Always.** The product, market, competitors, regions and personas. |
| `docs/mirofish/launch-post-v1.md` | Runs A, C and D: the product as it exists today. |
| `docs/mirofish/launch-post-v2-studio-layer.md` | Run B only: the hypothetical paid studio edition. **Never upload both launch posts together.** The agents would mix the two versions up. |

---

## The run plan

| Run | Purpose | Seeds | Rounds (Step 2) |
|---|---|---|---|
| **0 — Pilot** | Check quality and cost before spending more | seed + v1 | Tick *custom rounds* and set **24** |
| **A — Launch as is** | How the real, current app is received | seed + v1 | Let MiroFish plan it (about 72–168) |
| **B — Studio edition** | Would studios pay for the planned team layer? | seed + v2 | Auto |
| **C1 / C2 — Region** | India-first versus international-first | seed + v1 | Auto, two separate runs |
| **D — Messaging** | Which promise lands with which group | seed + v1 | Auto |

In Step 2, leave **both platforms** (Twitter-like and Reddit-like) switched on. The developer audience lives on Reddit and X, so both matter. Keep the default persona settings.

---

## Field values

### Run 0 and Run A — launch as is

**Project name:** `DAT launch week — v1 as is`

**Simulation requirement** (paste exactly):

```
A solo developer from India publicly launches Daily Activity Tracker v1 — a free,
Windows-only, local-first activity tracker for creative professionals (described in
the seed document) — by posting the launch announcement in the launch-post seed on
Reddit (3D, VFX, game-dev and Indian tech/creator communities) and as an X thread.

Simulate the first 7 days of public reaction among the seed's people: freelance 3D
artists, studio owners, junior artists, production coordinators, agency operations
managers, indie game developers, technical artists, IT administrators,
data-protection officers, competing vendors (Rize, Clockk, Work-Review, Memtime) and
tech reviewers, in India, the US, the UK and the EU.

Predict: who tries it and why; who rejects it and why; the most repeated objections
(Windows-only, needing Python, no team features, local-AI hardware needs, fear of
surveillance); whether "nothing leaves your computer" builds trust or skepticism;
how it compares in people's eyes to free alternatives like Work-Review and
ActivityWatch; which missing features are requested most; how competitors respond;
and, extrapolating from the week's discussion, how many studios would pay for a team
version and at what price.
```

### Run B — studio edition (hypothetical)

**Project name:** `DAT launch week — v2 studio edition`

```
A solo developer from India announces Daily Activity Tracker v2 — the free local-first
personal tracker plus a new paid Studio edition (review-and-submit timesheets where
managers never see raw activity, clients and billable time, CSV export, shot and asset
attribution, Kitsu/Harvest/Toggl connectors, a team view, a signed installer) priced at
USD 5–10 per seat per month, INR 250–400 in India, or a one-time perpetual licence — by
posting the launch announcement in the v2 launch-post seed on Reddit (VFX, animation,
game-dev, agency and studio-owner communities) and as an X thread.

Simulate the first 7 days of reaction among the seed's people in India, the US, the UK
and the EU. Predict: which studio sizes and roles would buy, and which would not;
whether "managers only see submitted timesheets" satisfies both artists and owners, or
satisfies neither; whether the price is accepted in each region, and the per-seat
versus perpetual preference; which single feature decides purchases (review-and-submit,
the Kitsu connector, shot attribution, the installer); the strongest remaining blocker
(Windows-only, solo-developer support risk, missing security documentation); and how
Rize, Clockk, Memtime and production-tracker vendors would respond.
```

### Run C1 — India first

**Project name:** `DAT launch week — India first`

```
A solo developer from India launches Daily Activity Tracker v1 (seed document and v1
launch post) ONLY to the Indian market first: Indian animation, VFX, gaming and design
studios and freelancers in Mumbai, Pune, Hyderabad, Bengaluru, Chennai and Kerala, via
Indian Reddit/X creator and tech communities and studio-owner networks.

Simulate 7 days of reaction. Predict: uptake among Indian freelancers versus studio
owners; price sensitivity against local anchors (Desklog at Rs 280–390 per seat,
free 3-user plans); whether privacy and India's DPDP Act make local-first a selling
point, or whether owners prefer manager-visible monitoring tools; the support and
setup burden (Windows is dominant, but a Python install is required); and whether
India-first creates momentum the developer could later carry abroad.
```

### Run C2 — international first

**Project name:** `DAT launch week — international first`

```
A solo developer from India launches Daily Activity Tracker v1 (seed document and v1
launch post) ONLY to US, UK and EU creative studios, agencies and freelancers first,
via Reddit (r/blender, r/vfx, r/gamedev, agency communities), X and Hacker
News-style tech audiences.

Simulate 7 days of reaction. Predict: how the Windows-only limit lands with Mac-heavy
design agencies and Linux-based VFX studios versus Windows game and 3D studios;
reactions under GDPR, German works-council rules, US monitoring-notice laws and the
EU AI Act; trust in a local-first tool after the Microsoft Recall and Rewind/Limitless
controversies; comparison with Rize, Timely, Clockk, Memtime and free open-source
journals; and willingness to pay USD 5–10 per seat for a future team version.
```

### Run D — messaging test

**Project name:** `DAT launch week — messaging`

```
Using the seed document and v1 launch post, the solo developer tests three launch
messages for Daily Activity Tracker on Reddit and X during the same week:
(1) "Your timesheet fills itself, and nothing ever leaves your computer";
(2) "Know which shot, asset and client every hour went to, without asking artists
to log time";
(3) "A private AI journal of your workday".

Simulate 7 days of reaction among the seed's people in India, the US, the UK and the
EU. Predict which message wins with each group (freelancers, studio owners, junior
artists, producers and coordinators, agency managers, IT and data-protection staff),
which message draws the strongest objections and why, and which one the developer
should lead with.
```

---

## Step 5 — survey questions (ask these after each run)

Send these to **all agents**, or to a filtered group, so the answers can be compared:

1. Would you install Daily Activity Tracker this month? Why, or why not?
2. What is the single biggest reason you would not use it?
3. Does "nothing ever leaves your computer" make you trust it more, less, or not matter?
4. Which would you choose instead: Rize, Clockk, Memtime, Work-Review, ActivityWatch, or your current tool? Why?
5. What one feature would make you start using it?
6. *(Studio owners, producers and agency managers)* Would you pay USD 5–10 (or INR 250–400) per seat per month for a team version? What would make it a definite yes?
7. *(Artists)* Would you accept your studio using it if managers only saw the timesheets you review and submit?
8. Does Windows-only rule it out for you?
9. Is installing Python and LM Studio acceptable, or a deal-breaker?
10. If you could tell the developer one thing, what would it be?

## Step 5 — questions for the report agent

- Rank the objections by how often they came up and how strongly they were felt.
- Which personas became advocates, and what convinced them?
- Which personas actively argued against it, and what did they say?
- Estimate the share of people who would try it within the week, and the share likely to still use it after a month.
- How did competitor agents respond, and did any respond in a way that threatens the product?
- What should the developer build next to change the outcome the most?

---

## Reading the results

- **Treat the report as a sentiment rehearsal, not a forecast.** The agents are model-generated personas reacting to *these documents*, so the result reflects the seed. The seed is written honestly so the simulation doesn't flatter the app.
- **Compare runs with each other rather than taking numbers absolutely.** A versus B shows the value of the studio layer, C1 versus C2 shows region fit, and D shows the best message.
- **Check for agreement with the market research** (`reports/Studio activity tracker market.md`). Where the simulation and the research disagree, that's the interesting part.
