// ---- helpers --------------------------------------------------------------
const $ = (s) => document.querySelector(s);
const api = async (url, opts) => {
    const r = await fetch(url, opts);
    return r.json();
};
const esc = (s) => (s || "").replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// Only allow http(s) links through to an href — blocks javascript:/data: schemes.
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

// ---- icons ------------------------------------------------------------------
// One <use> reference into the sprite in index.html. Icons inherit currentColor,
// so a button's hover/active state recolours its icon for free.
const icon = (name, cls = "") =>
    `<svg class="ic ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// ---- category colours -------------------------------------------------------
// Categories come from classifier.py and are open-ended ("3D / Modeling",
// "Video / Editing", …), so match on prefix and fall back to a stable hash
// rather than assuming a fixed list.
const CAT_COLORS = [
    [/^cod/i,                                "--c-code"],
    [/^game/i,                               "--c-game"],
    [/^brows|^google|^github|^stack|^reddit|^article|^artstation/i, "--c-web"],
    [/^ai |^chatgpt|^claude|^gemini/i,       "--c-ai"],
    [/^comm/i,                               "--c-comm"],
    [/^2d|^design/i,                         "--c-design"],
    [/^3d/i,                                 "--c-3d"],
    [/^video|^music|^youtube|^record/i,      "--c-media"],
    [/^doc|^note/i,                          "--c-docs"],
    [/^idle/i,                               "--c-idle"],
    [/^system/i,                             "--c-sys"],
];
const CAT_PALETTE = ["--c-code", "--c-web", "--c-ai", "--c-comm", "--c-design",
                     "--c-3d", "--c-media", "--c-game", "--c-docs", "--c-sys"];

function catVar(label) {
    const s = (label || "").trim();
    for (const [re, v] of CAT_COLORS) if (re.test(s)) return v;
    let h = 0;
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    return CAT_PALETTE[h % CAT_PALETTE.length];
}

// The semantic map groups by family ("Coding" and "Game Dev" are both code-ish),
// which is fine for a dot but wrong for a chart: two slices sharing one colour
// are indistinguishable. So colours are assigned per dataset — the preferred
// hue when it is still free, otherwise the next unused one. "Coding" stays green
// while every other category in the same chart stays visually distinct.
let CAT_ASSIGN = new Map();

function assignCategoryColors(labels) {
    const used = new Set(), m = new Map();
    for (const l of labels) {                       // pass 1: preferred hue
        if (m.has(l)) continue;
        if (/^idle/i.test(l)) { m.set(l, "--c-idle"); continue; }
        const pref = catVar(l);
        if (!used.has(pref)) { m.set(l, pref); used.add(pref); }
    }
    for (const l of labels) {                       // pass 2: next free hue
        if (m.has(l)) continue;
        const free = CAT_PALETTE.find(p => !used.has(p)) || CAT_PALETTE[m.size % CAT_PALETTE.length];
        m.set(l, free); used.add(free);
    }
    CAT_ASSIGN = m;
    return m;
}

const catColor = (label) => `var(${CAT_ASSIGN.get(label) || catVar(label)})`;

// ---- micro-interactions -----------------------------------------------------
// Shared helpers used across the dashboard. All of them no-op when the user has
// asked the OS to reduce motion.
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");

/* Cursor spotlight: cards get --mx/--my so a soft pool of the accent tracks the
   pointer. Reads are batched into one rAF frame to avoid layout thrash.

   The same pass also emits --edge-proximity and --cursor-angle, the two values
   the border glow runs on (ported from React Bits' BorderGlow). Deriving them
   here rather than in a second listener means one pointermove handler, one
   getBoundingClientRect and one rAF for both effects — and because it is
   delegated off document it keeps working for cards rendered later, which
   matters when every list here re-renders on load. */
(function spotlight() {
    let pending = null;
    document.addEventListener("pointermove", (e) => {
        if (REDUCED.matches) return;
        const card = e.target.closest && e.target.closest(".card, .stat, .mt-card, .pg-card");
        if (!card) return;
        pending = { card, x: e.clientX, y: e.clientY };
        requestAnimationFrame(() => {
            if (!pending) return;
            const { card, x, y } = pending;
            pending = null;
            const r = card.getBoundingClientRect();
            const lx = x - r.left, ly = y - r.top;
            card.style.setProperty("--mx", `${lx}px`);
            card.style.setProperty("--my", `${ly}px`);

            // Edge proximity: 0 at the centre, 100 exactly on the border. The
            // ratio is per-axis so it tracks the *rectangle*, not a circle —
            // a wide card lights up on its long sides at the right distance.
            const cx = r.width / 2, cy = r.height / 2;
            const dx = lx - cx, dy = ly - cy;
            const kx = dx !== 0 ? cx / Math.abs(dx) : Infinity;
            const ky = dy !== 0 ? cy / Math.abs(dy) : Infinity;
            const edge = Math.min(Math.max(1 / Math.min(kx, ky), 0), 1);

            // Angle from centre, rotated so 0deg is the top edge, matching the
            // conic-gradient mask's own origin.
            let deg = Math.atan2(dy, dx) * (180 / Math.PI) + 90;
            if (deg < 0) deg += 360;

            card.style.setProperty("--edge-proximity", (edge * 100).toFixed(2));
            card.style.setProperty("--cursor-angle", `${deg.toFixed(2)}deg`);
        });
    }, { passive: true });
})();

/* Embers: a slow updraft of motes behind the UI, coloured by --accent so they
   burn in whatever hue the current album art produced.

   Each mote gets its own size, lane, drift, speed and phase, so the field never
   reads as a repeating pattern. Everything after creation is CSS — no JS runs
   per frame, which matters for a dashboard that stays open all day. */
(function embers() {
    if (REDUCED.matches) return;                  // nothing to build at all

    const ALT_SHARE = 0.32;                       // fraction burning in --ember-b

    // Three depth planes. Distant motes are many, tiny, slow and dim; near ones
    // are few, large, fast and defocused. Populating the planes separately (not
    // one random size range) is what gives the field readable depth.
    // `sway` is a half-amplitude (the mote travels -sway .. +sway), and `swayT`
    // / `glowT` are periods in seconds. Keeping those periods unrelated to the
    // rise duration is what stops the combined path from ever looking like a
    // repeating loop.
    // Sizes and opacities are deliberately well above "tasteful": at 2px / 0.23
    // the motes measured out as literally imperceptible, and only ~21% of this
    // dashboard's background is even exposed (cards cover the rest), so the
    // effect has to be strong in the gaps to register at all.
    const PLANES = [
        { cls: "far",  n: 24, size: [1.8, 3.0],  dur: [38, 62], opacity: [.30, .48],
          glow: [2.4, 3.6], sway: [8, 20],  swayT: [7, 12],   glowT: [3, 5] },
        { cls: "",     n: 18, size: [3.2, 5.4],  dur: [20, 36], opacity: [.50, .72],
          glow: [2.8, 4.2], sway: [16, 38], swayT: [5, 9],    glowT: [2, 3.5] },
        { cls: "near", n: 9,  size: [6.0, 11.0], dur: [10, 18], opacity: [.62, .88],
          glow: [3.0, 4.8], sway: [30, 66], swayT: [3.5, 6],  glowT: [1.2, 2.2] },
    ];

    const layer = document.createElement("div");
    layer.className = "embers";
    layer.setAttribute("aria-hidden", "true");
    layer.innerHTML = `<div class="ember-haze h1"></div><div class="ember-haze h2"></div>`;

    // The motes get their own sub-layer so playback state can fade and freeze
    // the entire field by toggling one class, rather than touching all 51
    // elements (and without disturbing the haze, which is the ambient light
    // the glass panes refract).
    const motes = document.createElement("div");
    motes.className = "ember-motes";

    const grain = document.createElement("div");
    grain.className = "ember-grain";
    grain.setAttribute("aria-hidden", "true");

    const vignette = document.createElement("div");
    vignette.className = "ember-vignette";
    vignette.setAttribute("aria-hidden", "true");

    const rand = (lo, hi) => lo + Math.random() * (hi - lo);
    const pick = ([lo, hi]) => rand(lo, hi);

    for (const p of PLANES) {
        for (let i = 0; i < p.n; i++) {
            const e = document.createElement("span");
            e.className = "ember" + (p.cls ? ` ${p.cls}` : "") +
                          (Math.random() < ALT_SHARE ? " alt" : "");
            const size = pick(p.size);
            const dur = pick(p.dur);
            const swayT = pick(p.swayT);
            e.style.setProperty("--s", `${size.toFixed(2)}px`);
            e.style.setProperty("--x", `${rand(-4, 102).toFixed(2)}%`);
            e.style.setProperty("--g", `${(size * pick(p.glow)).toFixed(1)}px`);
            e.style.setProperty("--sway", `${(pick(p.sway) * (Math.random() < .5 ? -1 : 1)).toFixed(0)}px`);
            e.style.setProperty("--d", `${dur.toFixed(1)}s`);
            e.style.setProperty("--sd", `${swayT.toFixed(2)}s`);
            e.style.setProperty("--fd", `${pick(p.glowT).toFixed(2)}s`);
            e.style.setProperty("--o", pick(p.opacity).toFixed(2));
            // Negative delay starts each mote mid-flight, so the field is
            // already populated on load instead of filling in from the bottom.
            // The drift gets its own phase so motes don't all turn together.
            e.style.setProperty("--delay", `${-rand(0, dur).toFixed(1)}s`);
            e.style.setProperty("--sdelay", `${-rand(0, swayT).toFixed(2)}s`);

            // The mote itself lives in a child so rise and drift stay on
            // separate elements — see the two-element note in style.css.
            e.appendChild(document.createElement("i"));
            motes.appendChild(e);
        }
    }
    layer.appendChild(motes);

    // All three sit at z-index 0, so paint order is DOM order and must end up
    // embers -> vignette -> grain (grain on top, over everything it textures).
    // prepend inserts at the front, so they go in reverse.
    const mount = () => {
        document.body.prepend(grain);
        document.body.prepend(vignette);
        document.body.prepend(layer);
    };
    if (document.body) mount();
    else document.addEventListener("DOMContentLoaded", mount, { once: true });
})();

/* Count numbers up instead of snapping them into place. Handles both plain
   counts ("5") and the app's duration strings ("2h 21m"), so a stat re-render
   animates from whatever was previously on screen. */
function animateValue(el, next) {
    if (!el) return;
    const prev = el.textContent;
    if (prev === next) return;
    if (REDUCED.matches) { el.textContent = next; return; }

    const asMinutes = (s) => {
        const m = /^(?:(\d+)h)?\s*(?:(\d+)m)?$/.exec((s || "").trim());
        if (!m || (!m[1] && !m[2])) return null;
        return (+(m[1] || 0)) * 60 + (+(m[2] || 0));
    };
    const fmtMinutes = (v) => {
        const h = Math.floor(v / 60), mm = Math.round(v % 60);
        return h ? `${h}h ${mm}m` : `${mm}m`;
    };

    let from, to, fmt;
    const pm = asMinutes(prev), nm = asMinutes(next);
    if (pm !== null && nm !== null) {
        from = pm; to = nm; fmt = fmtMinutes;
    } else if (/^\d+$/.test(prev || "") && /^\d+$/.test(next)) {
        from = +prev; to = +next; fmt = (v) => String(Math.round(v));
    } else {
        el.textContent = next; return;                 // "5m", "–", anything else
    }
    if (from === to) { el.textContent = next; return; }

    const dur = 620, t0 = performance.now();
    const step = (now) => {
        const p = Math.min(1, (now - t0) / dur);
        const eased = 1 - Math.pow(1 - p, 3);          // ease-out cubic
        el.textContent = fmt(from + (to - from) * eased);
        if (p < 1) requestAnimationFrame(step);
        else el.textContent = next;                    // land on the exact string
    };
    requestAnimationFrame(step);
    // rAF is paused while the tab is hidden, so guarantee the final value lands
    // even if the animation never runs a single frame.
    clearTimeout(el._animGuard);
    el._animGuard = setTimeout(() => { el.textContent = next; }, dur + 140);
}

/* One floating tooltip, reused by every chart. Replaces the native <title>
   tooltip, which is slow to appear and cannot be styled. */
const tip = (() => {
    let el = null;
    const ensure = () => {
        if (!el) {
            el = document.createElement("div");
            el.className = "tip";
            el.setAttribute("role", "tooltip");
            document.body.appendChild(el);
        }
        return el;
    };
    return {
        show(x, y, name, value, color) {
            const t = ensure();
            t.innerHTML =
                `<div class="tip-name">${color ? `<span class="tip-dot" style="background:${color}"></span>` : ""}${esc(name)}</div>` +
                (value ? `<div class="tip-val">${esc(value)}</div>` : "");
            t.style.left = `${x}px`;
            t.style.top = `${y}px`;
            t.classList.add("show");
        },
        move(x, y) {
            if (el) { el.style.left = `${x}px`; el.style.top = `${y}px`; }
        },
        hide() { if (el) el.classList.remove("show"); },
    };
})();

/* Attach the shared tooltip to any element, reading its content from data-*. */
function bindTip(el, name, value, color) {
    el.addEventListener("pointerenter", (e) => tip.show(e.clientX, e.clientY, name, value, color));
    el.addEventListener("pointermove", (e) => tip.move(e.clientX, e.clientY));
    el.addEventListener("pointerleave", tip.hide);
}

let toastTimer;
// `action` adds a button: { label, run }. The message then stays longer, and as
// long as the button has focus or the pointer is on it.
function toast(msg, action) {
    let t = $("#toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; t.className = "toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer);
    const hide = () => {
        if (action && t.matches(":hover, :focus-within")) toastTimer = setTimeout(hide, 1500);
        else { t.classList.remove("show"); t.querySelector("button")?.remove(); }
    };
    if (action) {
        const b = document.createElement("button");
        b.type = "button"; b.className = "btn small"; b.textContent = action.label;
        b.onclick = () => { b.disabled = true; clearTimeout(toastTimer); t.classList.remove("show"); b.remove(); action.run(); };
        t.append(b);
    }
    toastTimer = setTimeout(hide, action ? 9000 : 2200);
}

// ---- modal (with optional sub-tasks) ---------------------------------------
let _modalSubmit = null;
function openModal(opts, onSubmit) {
    $("#modalTitle").textContent = opts.title;
    $("#modalLabel").textContent = opts.label;
    $("#modalInput").placeholder = opts.placeholder || "";
    $("#modalInput").value = opts.value || "";
    $("#modalOk").textContent = opts.okText || "Add";
    $("#modalSubWrap").hidden = !opts.subtasks;
    $("#subList").innerHTML = "";
    _modalSubmit = onSubmit;
    $("#modal").hidden = false;
    setTimeout(() => $("#modalInput").focus(), 30);
}
function addSubRow(text = "", done = false) {
    const row = document.createElement("div");
    row.className = "sub-row";
    row.innerHTML = `
        <div class="sub-check ${done ? "on" : ""}" role="checkbox" tabindex="0" aria-checked="${done}">${done ? icon("check") : ""}</div>
        <input class="sub-input" type="text" placeholder="Enter a sub-task…" value="${esc(text).replace(/"/g, "&quot;")}">
        <button type="button" class="sub-del" title="Remove" aria-label="Remove sub-task">${icon("x", "ic-sm")}</button>`;
    const check = row.querySelector(".sub-check");
    check.onclick = () => {
        const on = check.classList.toggle("on");
        check.innerHTML = on ? icon("check") : "";
        check.setAttribute("aria-checked", on);
    };
    row.querySelector(".sub-del").onclick = () => row.remove();
    row.querySelector(".sub-input").addEventListener("keydown", e => {
        if (e.key === "Enter") { e.preventDefault(); addSubRow(); }
    });
    $("#subList").appendChild(row);
    row.querySelector(".sub-input").focus();
}
function collectSubtasks() {
    return [...$("#subList").querySelectorAll(".sub-row")].map(r => ({
        text: r.querySelector(".sub-input").value.trim(),
        done: r.querySelector(".sub-check").classList.contains("on"),
    })).filter(s => s.text);
}
function closeModal() { $("#modal").hidden = true; _modalSubmit = null; }
function submitModal() {
    const v = $("#modalInput").value.trim();
    const cb = _modalSubmit;
    const subs = $("#modalSubWrap").hidden ? [] : collectSubtasks();
    if (v && cb) { closeModal(); cb(v, subs); } else { closeModal(); }
}
$("#subAdd").addEventListener("click", () => addSubRow());
$("#modalClose").addEventListener("click", closeModal);
$("#modalCancel").addEventListener("click", closeModal);
$("#modalOk").addEventListener("click", submitModal);
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") closeModal(); });
$("#modalInput").addEventListener("keydown", e => {
    if (e.key === "Enter") submitModal();
    if (e.key === "Escape") closeModal();
});

// ---- nav -------------------------------------------------------------------
// A single rail slides between items rather than blinking on and off, which
// keeps the eye connected to where the selection went.
const navInd = document.createElement("span");
navInd.className = "nav-ind";
document.querySelector(".nav").appendChild(navInd);

function moveNavIndicator() {
    const active = document.querySelector(".navitem.active");
    const nav = document.querySelector(".nav");
    if (!active || getComputedStyle(navInd).display === "none") return;
    const a = active.getBoundingClientRect(), n = nav.getBoundingClientRect();
    navInd.style.setProperty("--ind-y", `${a.top - n.top + (a.height - 18) / 2}px`);
    navInd.classList.add("on");
}

document.querySelectorAll(".navitem").forEach(tab => {
    tab.addEventListener("click", () => {
        document.querySelectorAll(".navitem").forEach(t => t.classList.remove("active"));
        document.querySelectorAll(".tabpane").forEach(p => p.classList.remove("active"));
        tab.classList.add("active");
        $("#tab-" + tab.dataset.tab).classList.add("active");
        moveNavIndicator();
        if (tab.dataset.tab === "today") loadToday();
        if (tab.dataset.tab === "review") loadReview();
        if (tab.dataset.tab === "reports") loadDays();
        if (tab.dataset.tab === "test") loadTestState();
        if (tab.dataset.tab === "plugins") loadPlugins();
        if (tab.dataset.tab === "meetings") loadMeetings();
        if (tab.dataset.tab === "links") loadLinks();
        if (tab.dataset.tab === "settings") loadSettings();
        ntStopPolling();                       // never poll from another tab
        if (tab.dataset.tab === "notes") { loadNotes(true); ntStartPolling(); }
    });
});

moveNavIndicator();
window.addEventListener("resize", moveNavIndicator);

// ---- boot (runs first so a later listener error can't block data load) -----
loadStatus();
loadToday();
setInterval(() => {
    if ($("#tab-today").classList.contains("active")) loadToday();
    loadStatus();
}, 60000);

// ---- status / controls ----------------------------------------------------
function fmtDateLine(iso) {
    try {
        const d = new Date(iso + "T00:00:00");
        return d.toLocaleDateString(undefined, { weekday: "long", day: "2-digit", month: "short", year: "numeric" });
    } catch (e) { return iso; }
}

let cachedToday = null;

async function loadStatus() {
    const s = await api("/api/status");
    cachedToday = s.today;
    $('.navitem[data-tab="test"]').hidden = !s.dev;
    setupStatus(s.setup_done);
    const shortModel = s.ai_model ? s.ai_model.split("/").pop() : "";
    $("#subtitle").textContent = fmtDateLine(s.today) + (s.paused ? " · paused" : "");
    const lm = $("#lmStatus");
    if (lm) lm.innerHTML = s.ai_enabled
        ? `<span class="dot on"></span><span class="lm-txt">LM Studio<span class="lm-model">${esc(shortModel)}</span></span>`
        : `<span class="dot off"></span><span class="lm-txt">${s.ai_wanted ? "LM Studio" : "AI reports"}<span class="lm-model">${s.ai_wanted ? "offline · simple reports" : "off"}</span></span>`;
    const pb = $("#pauseBtn");
    pb.innerHTML = s.paused ? icon("play") + "<span>Resume</span>" : icon("pause") + "<span>Pause</span>";
    pb.classList.toggle("active", s.paused);
    const ab = $("#autostartBtn");
    ab.classList.toggle("active", s.autostart);
    ab.innerHTML = icon("settings") + `<span>Autostart${s.autostart ? " on" : ""}</span>`;
}
$("#pauseBtn").addEventListener("click", async () => {
    const r = await api("/api/pause", { method: "POST" });
    toast(r.paused ? "Tracking paused" : "Tracking resumed");
    loadStatus();
});
$("#autostartBtn").addEventListener("click", async () => {
    const r = await api("/api/autostart/toggle", { method: "POST" });
    toast(r.autostart ? "Will start on login" : "Autostart disabled");
    loadStatus();
});
// Write a day's report. One the AI wrote is only replaced by a simple one if the
// user agrees. Returns the message to show.
async function writeReport(day) {
    const post = (more) => api("/api/report/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ day, ...more }) });
    let r = await post();
    if (r.kept_ai) {
        if (!confirm("The AI can't be used right now. Replace this AI-written report with a simple one?")) return "Kept the AI-written report.";
        r = await post({ replace_ai: true });
    }
    return "Report written (" + (r.engine || "rule-based") + ")";
}

$("#genBtn").addEventListener("click", async () => {
    $("#genBtn").innerHTML = icon("sparkle") + "<span>generating…</span>";
    $("#genBtn").disabled = true;
    const day = (await api("/api/status")).today, said = await writeReport(day);
    $("#genBtn").innerHTML = icon("sparkle") + "<span>Generate Report</span>";
    $("#genBtn").disabled = false;
    toast(said);
    document.querySelector('.navitem[data-tab="reports"]').click();
    await loadDays();
    loadReport(day);
});
$("#refreshBtn").addEventListener("click", loadToday);

// ---- charts ----------------------------------------------------------------
// Both charts are hand-drawn SVG rather than a charting library: they read their
// colours from the CSS custom properties, so the whole theme stays in style.css
// and the app keeps working with no network and no vendored dependency.

const R = 62, CIRC = 2 * Math.PI * R;      // donut geometry (viewBox 160x160)

function renderDonut(el, rows, totalLabel) {
    const total = rows.reduce((s, r) => s + r.seconds, 0);
    if (!total) {
        el.innerHTML = `<div class="empty">${icon("pie")}No activity tracked yet today.</div>`;
        return;
    }
    let off = 0;
    const geom = rows.map(r => {
        const len = (r.seconds / total) * CIRC;
        // 2px visual gap between slices, but never let a slice vanish
        const draw = Math.max(len - 2, Math.min(len, 1.5));
        const g = { ...r, draw, off, pct: Math.round((r.seconds / total) * 100) };
        off += len;
        return g;
    });
    // Segments start collapsed and are expanded on the next frame so the ring
    // draws itself in; the transition lives on .donut-seg in the stylesheet.
    const segs = geom.map(g => `<circle class="donut-seg" cx="80" cy="80" r="${R}"
            stroke="${catColor(g.label)}"
            stroke-dasharray="0 ${CIRC.toFixed(2)}"
            stroke-dashoffset="${(-g.off).toFixed(2)}"
            data-draw="${g.draw.toFixed(2)}"></circle>`).join("");

    el.innerHTML = `
        <div class="donut-wrap">
            <div class="donut">
                <svg viewBox="0 0 160 160" role="img" aria-label="Time by category">
                    <circle cx="80" cy="80" r="${R}" fill="none" stroke="var(--surface-3)" stroke-width="13"/>
                    ${segs}
                </svg>
                <div class="donut-mid">
                    <span class="dm-val">${esc(totalLabel)}</span>
                    <span class="dm-lab">tracked</span>
                </div>
            </div>
            <div class="donut-legend">
                ${geom.map((g, i) => `
                    <div class="dl-row" data-i="${i}">
                        <span class="dl-dot" style="background:${catColor(g.label)}"></span>
                        <span class="dl-name">${esc(g.label)}</span>
                        <span class="dl-val">${esc(g.human)}</span>
                    </div>`).join("")}
            </div>
        </div>`;

    const donut = el.querySelector(".donut");
    const legend = el.querySelector(".donut-legend");
    const midVal = el.querySelector(".dm-val");
    const midLab = el.querySelector(".dm-lab");
    const segEls = [...el.querySelectorAll(".donut-seg")];
    const rowEls = [...el.querySelectorAll(".dl-row")];

    // Expand the segments from zero so the ring draws itself in.
    //
    // The timeout is not belt-and-braces: requestAnimationFrame does not fire
    // at all while the tab is hidden, and this dashboard re-renders on a 60s
    // poll. Without it, coming back to a backgrounded tab would show an empty
    // ring forever. The callback is idempotent, so whichever fires first wins.
    const expand = () => segEls.forEach(s => {
        const d = parseFloat(s.dataset.draw);
        if (!isNaN(d)) s.setAttribute("stroke-dasharray", `${d} ${(CIRC - d).toFixed(2)}`);
    });
    requestAnimationFrame(() => requestAnimationFrame(expand));
    setTimeout(expand, 260);

    // Hovering either the slice or its legend row highlights the pair and
    // swaps the centre total for that category — the number you want is where
    // you are already looking, instead of in a tooltip you have to track.
    const enter = (i) => {
        const g = geom[i];
        donut.classList.add("dim");
        legend.classList.add("dim");
        rowEls[i].classList.add("hot");
        donut.style.setProperty("--hover-col", catColor(g.label));
        midVal.textContent = g.human;
        midLab.textContent = `${g.pct}% · ${g.label}`;
    };
    const leave = () => {
        donut.classList.remove("dim");
        legend.classList.remove("dim");
        rowEls.forEach(r => r.classList.remove("hot"));
        midVal.textContent = totalLabel;
        midLab.textContent = "tracked";
        tip.hide();
    };

    segEls.forEach((s, i) => {
        const g = geom[i];
        s.addEventListener("pointerenter", (e) => {
            enter(i);
            tip.show(e.clientX, e.clientY, g.label, `${g.human} · ${g.pct}%`, catColor(g.label));
        });
        s.addEventListener("pointermove", (e) => tip.move(e.clientX, e.clientY));
        s.addEventListener("pointerleave", leave);
    });
    rowEls.forEach((r, i) => {
        r.addEventListener("pointerenter", () => enter(i));
        r.addEventListener("pointerleave", leave);
    });
}

// "HH:MM" -> minutes since midnight. "now" resolves to the current time.
function toMin(hhmm) {
    if (!hhmm) return null;
    if (hhmm === "now") { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); }
    const m = /^(\d{1,2}):(\d{2})$/.exec(hhmm);
    return m ? (+m[1]) * 60 + (+m[2]) : null;
}
const minLabel = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

function renderDayStrip(el, timeline) {
    const segs = timeline
        .map(t => ({ ...t, s: toMin(t.start), e: toMin(t.end) }))
        .filter(t => t.s !== null && t.e !== null && t.e > t.s);

    if (!segs.length) {
        el.innerHTML = `<div class="ds-track"><div class="ds-empty">Your day will draw itself here as you work.</div></div>`;
        return;
    }
    // Window the strip to the actual working day, padded to whole hours.
    const lo = Math.floor(Math.min(...segs.map(t => t.s)) / 60) * 60;
    const hi = Math.ceil(Math.max(...segs.map(t => t.e)) / 60) * 60;
    const span = Math.max(hi - lo, 60);
    const pct = (m) => ((m - lo) / span) * 100;

    const bars = segs.map((t, i) => `
        <div class="ds-seg" style="
            --i:${i};
            left:${pct(t.s).toFixed(3)}%;
            width:${Math.max(pct(t.e) - pct(t.s), .35).toFixed(3)}%;
            background:${t.idle ? "var(--c-idle)" : catColor(t.category)}"></div>`).join("");

    const now = toMin("now");
    const marker = now >= lo && now <= hi
        ? `<div class="ds-now" style="left:${pct(now).toFixed(3)}%" title="Now"></div>` : "";

    // Four evenly spaced hour ticks across the window.
    const ticks = [0, 1, 2, 3].map(i => minLabel(lo + Math.round((span * i) / 3)));
    el.innerHTML = `
        <div class="ds-track">${bars}${marker}</div>
        <div class="ds-axis">${ticks.map(t => `<span>${t}</span>`).join("")}</div>`;

    el.querySelectorAll(".ds-seg").forEach((node, i) => {
        const t = segs[i];
        bindTip(node,
            t.idle ? "Idle" : t.app,
            `${t.start}–${t.end} · ${t.dur_h}`,
            t.idle ? "var(--c-idle)" : catColor(t.category));
    });
}

// ---- TODAY ----------------------------------------------------------------
async function loadToday() {
    const d = await api("/api/today");
    animateValue($("#stTotal"), d.total_h);
    animateValue($("#stIdle"), d.idle_h);
    animateValue($("#stProj"), String(d.projects.length));
    animateValue($("#stApps"), String(d.by_app.length));

    // Assign colours once, from the biggest category down, so the donut, the day
    // strip and the timeline dots all agree on what each category looks like.
    assignCategoryColors([
        ...d.by_category.map(c => c.label),
        ...d.timeline.map(t => t.category).filter(Boolean),
    ]);

    renderDayStrip($("#dayStrip"), d.timeline);
    renderDonut($("#catChart"), d.by_category, d.total_h);

    $("#projList").innerHTML = d.projects.length ? d.projects.map(p => `
        <div class="proj">
            <div><div class="proj-name">${esc(p.project)}</div><div class="proj-app">${esc(p.app)}</div></div>
            <div class="proj-time">${p.human}</div>
        </div>`).join("") : `<div class="empty">${icon("folder")}Nothing here yet.</div>`;

    $("#timeline").innerHTML = d.timeline.length ? d.timeline.map(t => `
        <div class="tl ${t.idle ? "idle" : ""} ${t.end === "now" ? "live" : ""}">
            <span class="tl-time">${esc(t.start)}–${esc(t.end)}</span>
            <span class="tl-cat" style="background:${t.idle ? "var(--c-idle)" : catColor(t.category)}"></span>
            <span class="tl-app">${esc(t.app)}</span>
            <span class="tl-title">${esc(t.project ? t.project + " · " : "")}${esc(t.title)}</span>
            <span class="tl-dur">${esc(t.dur_h)}</span>
        </div>`).join("") : `<div class="empty">${icon("list")}The timeline will fill in as you work.</div>`;
}

// ---- NOW PLAYING -----------------------------------------------------------
// The Windows media session drives both the mini player and the UI accent: the
// dominant colour of the album art becomes --accent (server-side, already
// contrast-clamped), and the ghost washes behind everything follow it.

const DEFAULT_PALETTE = {
    accent: "#4ADE80", accent2: "#34D399", accentDim: "#2F9E5C", onAccent: "#0A0A0A",
    soft: "rgba(74,222,128,.10)", line: "rgba(74,222,128,.24)",
    wash1: "rgba(74,222,128,.055)", wash2: "rgba(52,211,153,.035)",
    // House ember pair: the app green and its harmonised partner. When a song
    // ends the fire cross-fades back to these rather than snapping.
    emberA: "#4ADE80", emberB: "#C9557E",
    coreA: "#D6F7E2", coreB: "#F6DDE6",
    haze1: "rgba(26,79,47,.55)", haze2: "rgba(61,26,38,.42)",
    glowStrong: "rgba(74,222,128,.28)",
};

let npKey = null;        // track identity, for the text/artwork
let npPainted = null;    // which track's palette is *currently applied*
let npTick = null;       // local 1s clock between server polls
let npState = { pos: 0, dur: 0, playing: false };

function applyPalette(p) {
    const s = document.documentElement.style;
    const q = p || DEFAULT_PALETTE;
    s.setProperty("--accent", q.accent);
    s.setProperty("--accent-2", q.accent2);
    s.setProperty("--accent-dim", q.accentDim);
    s.setProperty("--on-accent", q.onAccent);
    s.setProperty("--accent-soft", q.soft);
    s.setProperty("--accent-line", q.line);
    s.setProperty("--wash-1", q.wash1);
    s.setProperty("--wash-2", q.wash2);
    // Ember colours fall back to the house pair if an older payload lacks them.
    s.setProperty("--ember-a", q.emberA || DEFAULT_PALETTE.emberA);
    s.setProperty("--ember-b", q.emberB || DEFAULT_PALETTE.emberB);
    s.setProperty("--core-a", q.coreA || DEFAULT_PALETTE.coreA);
    s.setProperty("--core-b", q.coreB || DEFAULT_PALETTE.coreB);
    s.setProperty("--glow-strong", q.glowStrong || DEFAULT_PALETTE.glowStrong);
    s.setProperty("--haze-1", q.haze1 || DEFAULT_PALETTE.haze1);
    s.setProperty("--haze-2", q.haze2 || DEFAULT_PALETTE.haze2);
    updateFavicon(q);
}

/* Re-tint the favicon to the current accent.
   The sidebar logo is drawn from the live palette, so a fixed tab icon would
   stop matching its own logo the moment a song changed. Same 32-unit geometry
   as static/icons/favicon.svg, the #i-mark sprite and the tray icon in app.py,
   redrawn as a data URI. */
const MARK_BARS = [[5, 15.6, 22], [7.4, 18.8, 17.2], [10, 22, 12], [13, 25.2, 6]];

/* The sun, as the accent lifted 42% toward white. color-mix() does this in CSS
   for the sprite; a data URI gets no stylesheet, so it is computed here from
   the same ratio. Anything the server sends that is not #rrggbb (it can send
   rgba()) falls through to the accent itself rather than drawing nothing. */
function sunTint(hex) {
    const m = /^#([0-9a-f]{6})$/i.exec(String(hex || "").trim());
    if (!m) return hex;
    const n = parseInt(m[1], 16);
    const mix = (c) => Math.round(c * .58 + 255 * .42);
    return "#" + [mix(n >> 16 & 255), mix(n >> 8 & 255), mix(n & 255)]
        .map((c) => c.toString(16).padStart(2, "0")).join("");
}

function updateFavicon(q) {
    const link = document.querySelector('link[rel="icon"][type="image/svg+xml"]');
    if (!link) return;
    const bars = MARK_BARS.map(([x, y, w]) =>
        `<rect x="${x}" y="${y}" width="${w}" height="2.2" rx="1.1" fill="${q.accent}"/>`).join("");
    const svg =
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">` +
        `<rect width="32" height="32" rx="8" fill="#0A0A0A"/>` +
        `<path d="M5.4 14.2A10.6 10.6 0 0 1 26.6 14.2Z" fill="${sunTint(q.accent)}"/>` +
        bars +
        `</svg>`;
    // No url(#id) references left in the markup, so every '#' here is a colour.
    link.href = "data:image/svg+xml," + svg.replace(/#/g, "%23").replace(/"/g, "'");
}

const mmss = (s) => {
    s = Math.max(0, Math.floor(s || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

function paintProgress() {
    const { pos, dur } = npState;
    $("#plBar").style.width = dur > 0 ? `${Math.min(100, (pos / dur) * 100)}%` : "0%";
    $("#plPos").textContent = mmss(pos);
    $("#plDur").textContent = dur > 0 ? mmss(dur) : "--:--";
}

/* The ember field is lit by the music. While something is actually playing the
   motes rise and drift; when playback pauses — or there is no media session at
   all — they settle out and freeze. That turns a decorative loop into motion
   that reports state, and a paused field costs nothing to composite. The haze
   is deliberately left drifting: it is the ambient light the glass refracts,
   and freezing it too made the whole room look dead rather than quiet. */
function setEmberActivity(playing) {
    const layer = document.querySelector(".embers");   // absent under reduced-motion
    if (layer) layer.classList.toggle("idle", !playing);
}

async function loadNowPlaying() {
    let d;
    try { d = await api("/api/nowplaying"); } catch (e) { return; }

    const player = $("#player");
    const t = d && d.track;
    // Nothing playing (or no media session): hide the player and fall back to
    // the app's own green rather than leaving a stale album colour behind.
    if (!t || !t.title) {
        player.hidden = true;
        setEmberActivity(false);              // no media session -> field at rest
        if (npPainted !== null) { npKey = npPainted = null; applyPalette(null); }
        return;
    }

    player.hidden = false;
    player.classList.toggle("playing", !!d.playing);
    setEmberActivity(!!d.playing);
    npState = { pos: t.position, dur: t.duration, playing: !!d.playing };

    if (t.key !== npKey) {                       // new track -> new text + art
        npKey = t.key;
        // Title is wrapped so it can marquee itself when it overflows.
        const titleEl = $("#plTitle");
        titleEl.innerHTML = `<span>${esc(t.title)}</span>`;
        titleEl.title = t.title;
        $("#plArtist").textContent = t.artist || t.album || "";
        $("#plArtist").title = t.artist || "";
        // Only mark it scrolling if it genuinely doesn't fit. setTimeout rather
        // than rAF so the measurement still happens on a hidden tab.
        setTimeout(() => {
            const inner = titleEl.firstElementChild;
            titleEl.classList.toggle("overflowing",
                !!inner && inner.scrollWidth > titleEl.clientWidth + 2);
        }, 0);

        // Cross-fade the artwork rather than letting the new file pop in.
        const art = $("#plArt");
        const next = `/api/nowplaying/art?k=${encodeURIComponent(t.key)}`;
        const swap = () => {
            art.src = next;
            art.alt = t.album ? `Cover art: ${t.album}` : "Album cover";
            art.addEventListener("load", () => art.classList.remove("swapping"), { once: true });
            // If it errors or is cached, don't leave it stuck invisible.
            art.addEventListener("error", () => art.classList.remove("swapping"), { once: true });
            setTimeout(() => art.classList.remove("swapping"), 600);
        };
        if (art.src && !REDUCED.matches) {
            art.classList.add("swapping");
            setTimeout(swap, 180);
        } else {
            swap();
        }
    }
    // Tracked separately from npKey: the palette must be re-applied whenever the
    // applied theme drifts from the playing track — not only when the song
    // changes — otherwise a reset (e.g. playback stopped, then the same track
    // resumed) would leave the UI stuck on the fallback green.
    if (d.palette && t.key !== npPainted) {
        applyPalette(d.palette);
        npPainted = t.key;
    }

    $("#plPlay").innerHTML = icon(d.playing ? "pause" : "play");
    paintProgress();
}

// Advance the progress bar locally so it moves every second, not every poll.
function startNpClock() {
    clearInterval(npTick);
    npTick = setInterval(() => {
        if (npState.playing && npState.dur > 0 && npState.pos < npState.dur) {
            npState.pos += 1;
            paintProgress();
        }
    }, 1000);
}

async function npControl(action) {
    await api("/api/nowplaying/control", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
    });
    // Spotify needs a moment to report the new state back through SMTC.
    setTimeout(loadNowPlaying, 260);
    setTimeout(loadNowPlaying, 900);
}

$("#plPlay").addEventListener("click", () => npControl("playpause"));
$("#plPrev").addEventListener("click", () => npControl("prev"));
$("#plNext").addEventListener("click", () => npControl("next"));

loadNowPlaying();
startNpClock();
setInterval(loadNowPlaying, 4000);

// ---- REPORTS --------------------------------------------------------------
let reportDays = [];        // list of days that have data, newest first
let currentDay = null;
const STATUS_OPTS = [["done", "Done"], ["in_progress", "In Progress"], ["pending", "Pending"]];

async function loadDays() {
    reportDays = await api("/api/days");
    const today = cachedToday || (await api("/api/status")).today;
    if (reportDays.length && !reportDays.includes(today)) reportDays.unshift(today);
    if (!reportDays.length) reportDays = [today];

    // Always reload so todos/tasks changed elsewhere show without a refresh.
    loadReport(reportDays.includes(currentDay) ? currentDay : reportDays[0]);
}


async function loadReport(day) {
    currentDay = day;
    updateDatePicker(day);

    const r = await api("/api/report/" + day);
    const today = cachedToday || (await api("/api/status")).today;
    $("#rTitle").innerHTML = `${new Date(day + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" })}
        ${r.generated ? `<span class="badge-ok">${icon("check", "ic-sm")} Generated</span>`
                      : '<span class="badge-muted">Not generated</span>'}`;
    const eng = r.engine ? (r.engine.startsWith("lmstudio:") ? r.engine.split("/").pop() + " (LM Studio)" : r.engine) : "—";
    $("#rMeta").textContent = r.generated
        ? `Generated at ${r.generated_at || "—"} · AI Model: ${eng}` + (r.edited ? " · edited" : "")
        : "No report yet — click Regenerate with AI (or the top Generate Report).";

    $("#rChanged").hidden = !r.changed_since_report;

    // stat cards
    $("#rStats").innerHTML = [
        ["Active Time", r.stats.active, "clock"], ["Idle / Breaks", r.stats.idle, "coffee"],
        ["Projects Touched", r.stats.projects, "folder"], ["Apps Used", r.stats.apps, "window"]
    ].map(([l, v, ic], i) => `
        <div class="stat reveal" style="--i:${i}">
            <span class="stat-label">${icon(ic)} ${l}</span>
            <span class="stat-val">${esc(String(v))}</span>
        </div>`).join("");

    renderWorkTable(r.tasks);

    // breakdown
    assignCategoryColors(r.breakdown.map(b => b.label));
    const maxPct = r.breakdown.reduce((m, b) => Math.max(m, b.seconds), 1);
    $("#rBreakdown").innerHTML = (r.breakdown.length ? r.breakdown.map(b => `
        <div class="bk-row">
            <span class="bk-dot" style="background:${catColor(b.label)}"></span>
            <span class="bk-label" title="${esc(b.label)}">${esc(b.label)}</span>
            <div class="bk-track"><div class="bk-fill" style="width:${Math.max(4, b.seconds / maxPct * 100)}%;background:${catColor(b.label)}"></div></div>
            <span class="bk-time">${esc(b.human)}</span><span class="bk-pct">${esc(String(b.pct))}%</span>
        </div>`).join("") : `<div class="empty">${icon("pie")}No activity.</div>`)
        + `<div class="bk-total"><span>Total Active Time</span><b>${esc(r.total_active)}</b></div>`;

    $("#rBreakdown").querySelectorAll(".bk-row").forEach((node, i) => {
        const b = r.breakdown[i];
        if (b) bindTip(node, b.label, `${b.human} · ${b.pct}% of tracked time`, catColor(b.label));
    });

    // todos for that day (with sub-tasks)
    $("#rTodoCount").textContent = r.todos.length ? `${r.todos_done} of ${r.todos.length} completed` : "";
    $("#rTodos").innerHTML = r.todos.length ? r.todos.map(t => {
        const hasSubs = t.sub_total > 0;
        return `
        <div class="todo-item">
            <div class="todo ${t.done ? "done" : ""}" data-id="${t.id}">
                <div class="checkbox ${t.done ? "on" : ""}" data-rtoggle="${t.id}" data-done="${t.done ? "true" : "false"}"
                     role="checkbox" tabindex="0" aria-checked="${t.done}" title="Click to ${t.done ? "uncheck" : "check"}">${t.done ? icon("check") : ""}</div>
                <button class="wt-expand ${hasSubs ? "open" : ""}" data-texp="${t.id}" title="Sub-tasks" aria-label="Toggle sub-tasks">${icon("chevR")}</button>
                <span class="todo-text">${esc(t.text)}</span>
                ${hasSubs ? `<span class="wt-prog">${t.sub_done}/${t.sub_total}</span>` : ""}
                ${t.carried && !t.done ? '<span class="tag">Carried over</span>' : ""}
                <button class="del" data-rdel="${t.id}" title="Delete todo" aria-label="Delete todo">${icon("trash", "ic-sm")}</button>
            </div>
            <div class="todo-subs ${hasSubs ? "open" : ""}" data-tsubs="${t.id}">
                ${(t.subtasks || []).map(s => `
                    <div class="wt-sub">
                        <div class="sub-check ${s.done ? "on" : ""}" data-tstoggle="${s.id}" data-tid="${t.id}" data-done="${s.done ? "true" : "false"}"
                             role="checkbox" tabindex="0" aria-checked="${s.done}">${s.done ? icon("check") : ""}</div>
                        <span class="wt-sub-text ${s.done ? "done" : ""}">${esc(s.text)}</span>
                        <button class="sub-del" data-tsdel="${s.id}" title="Remove" aria-label="Remove sub-task">${icon("x", "ic-sm")}</button>
                    </div>`).join("")}
                <button class="wt-subadd" data-tsubadd="${t.id}">${icon("plus", "ic-sm")} Add sub-task</button>
            </div>
        </div>`; }).join("") : `<div class="empty">No todos for this day.</div>`;
    // parent check (also syncs to Work Done)
    $("#rTodos").querySelectorAll("[data-rtoggle]").forEach(c => c.onclick = async () => {
        const nowDone = c.dataset.done !== "true";
        const text = c.closest(".todo").querySelector(".todo-text").textContent;
        await api(`/api/todos/${c.dataset.rtoggle}/toggle`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done: nowDone }) });
        await api(`/api/report/${day}/todo-task`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, done: nowDone }) });
        loadReport(day);
    });
    $("#rTodos").querySelectorAll("[data-rdel]").forEach(b => b.onclick = async () => {
        await api(`/api/todos/${b.dataset.rdel}`, { method: "DELETE" });
        loadReport(day);
    });
    // expand / sub-task check / delete / add
    $("#rTodos").querySelectorAll("[data-texp]").forEach(b => b.onclick = () => {
        const subs = $(`[data-tsubs="${b.dataset.texp}"]`);
        b.classList.toggle("open", subs.classList.toggle("open"));
    });
    $("#rTodos").querySelectorAll("[data-tstoggle]").forEach(c => c.onclick = async () => {
        await api(`/api/todo-subtask/${c.dataset.tstoggle}/toggle`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done: c.dataset.done !== "true", day, todo_id: c.dataset.tid }) });
        loadReport(day);
    });
    $("#rTodos").querySelectorAll("[data-tsdel]").forEach(b => b.onclick = async () => {
        await api(`/api/todo-subtask/${b.dataset.tsdel}?day=${day}`, { method: "DELETE" });
        loadReport(day);
    });
    $("#rTodos").querySelectorAll("[data-tsubadd]").forEach(b => b.onclick = () => {
        const tid = b.dataset.tsubadd;
        openModal({ title: "Add sub-task", label: "Sub-task", placeholder: "Enter a smaller step…", okText: "Add" }, async (text) => {
            await api(`/api/todo/${tid}/subtask`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, day }) });
            loadReport(day);
        });
    });

    $("#rNotes").textContent = r.ai_notes || "No notes.";
}

function renderWorkTable(tasks) {
    if (!tasks.length) {
        $("#workTable").innerHTML = `<div class="empty">${icon("inbox")}No work items yet. Click “Regenerate with AI” or “Add Task”.</div>`;
        return;
    }
    $("#workTable").innerHTML = `
        <div class="wt-head"><span>#</span><span>Task</span><span>Status</span><span>Actions</span></div>
        ${tasks.map((t, i) => {
        const hasSubs = t.sub_total > 0;
        return `
        <div class="wt-item">
            <div class="wt-row" data-id="${t.id}">
                <span class="wt-num">${i + 1}</span>
                <span class="wt-task">
                    <button class="wt-expand ${hasSubs ? "open" : ""}" data-exp="${t.id}" title="Sub-tasks" aria-label="Toggle sub-tasks">${icon("chevR")}</button>
                    <span class="wt-task-text" data-edit="${t.id}">${esc(t.text)}</span>
                    ${hasSubs ? `<span class="wt-prog">${t.sub_done}/${t.sub_total}</span>` : ""}
                </span>
                <span class="wt-status">
                    <select class="status-sel st-${t.status}" data-status="${t.id}">
                        ${STATUS_OPTS.map(([v, l]) => `<option value="${v}" ${v === t.status ? "selected" : ""}>${l}</option>`).join("")}
                    </select>
                </span>
                <span class="wt-act">
                    <button class="ic-btn" data-editbtn="${t.id}" title="Edit" aria-label="Edit task">${icon("pencil", "ic-sm")}</button>
                    <button class="ic-btn danger" data-delbtn="${t.id}" title="Delete" aria-label="Delete task">${icon("trash", "ic-sm")}</button>
                </span>
            </div>
            <div class="wt-subs ${hasSubs ? "open" : ""}" data-subs="${t.id}">
                ${(t.subtasks || []).map(s => `
                    <div class="wt-sub">
                        <div class="sub-check ${s.done ? "on" : ""}" data-stoggle="${s.id}" data-done="${s.done ? "true" : "false"}"
                             role="checkbox" tabindex="0" aria-checked="${s.done}">${s.done ? icon("check") : ""}</div>
                        <span class="wt-sub-text ${s.done ? "done" : ""}">${esc(s.text)}</span>
                        <button class="sub-del" data-sdel="${s.id}" title="Remove" aria-label="Remove sub-task">${icon("x", "ic-sm")}</button>
                    </div>`).join("")}
                <button class="wt-subadd" data-subadd="${t.id}">${icon("plus", "ic-sm")} Add sub-task</button>
            </div>
        </div>`; }).join("")}`;

    // status change
    $("#workTable").querySelectorAll("[data-status]").forEach(s => s.onchange = async () => {
        s.className = "status-sel st-" + s.value;
        await api(`/api/report/task/${s.dataset.status}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: s.value, day: currentDay }) });
        toast("Status updated");
    });
    // expand / collapse sub-tasks
    $("#workTable").querySelectorAll("[data-exp]").forEach(b => b.onclick = () => {
        const subs = $(`[data-subs="${b.dataset.exp}"]`);
        b.classList.toggle("open", subs.classList.toggle("open"));
    });
    // task text edit
    const startEditTask = (id) => {
        const span = $(`[data-edit="${id}"]`);
        if (!span || span.querySelector("input")) return;
        const old = span.textContent;
        span.innerHTML = `<input class="wt-input" value="${esc(old).replace(/"/g, "&quot;")}">`;
        const inp = span.querySelector("input"); inp.focus(); inp.select();
        const save = async () => {
            const v = inp.value.trim();
            if (v && v !== old) await api(`/api/report/task/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: v, day: currentDay }) });
            loadReport(currentDay);
        };
        inp.addEventListener("blur", save);
        inp.addEventListener("keydown", e => { if (e.key === "Enter") inp.blur(); if (e.key === "Escape") loadReport(currentDay); });
    };
    $("#workTable").querySelectorAll("[data-edit]").forEach(s => s.onclick = () => startEditTask(s.dataset.edit));
    $("#workTable").querySelectorAll("[data-editbtn]").forEach(b => b.onclick = () => startEditTask(b.dataset.editbtn));
    $("#workTable").querySelectorAll("[data-delbtn]").forEach(b => b.onclick = async () => {
        await api(`/api/report/task/${b.dataset.delbtn}?day=${currentDay}`, { method: "DELETE" });
        loadReport(currentDay);
    });
    // sub-task check / delete / add
    $("#workTable").querySelectorAll("[data-stoggle]").forEach(c => c.onclick = async () => {
        await api(`/api/report/subtask/${c.dataset.stoggle}/toggle`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done: c.dataset.done !== "true", day: currentDay }) });
        loadReport(currentDay);
    });
    $("#workTable").querySelectorAll("[data-sdel]").forEach(b => b.onclick = async () => {
        await api(`/api/report/subtask/${b.dataset.sdel}?day=${currentDay}`, { method: "DELETE" });
        loadReport(currentDay);
    });
    $("#workTable").querySelectorAll("[data-subadd]").forEach(b => b.onclick = () => {
        const tid = b.dataset.subadd;
        openModal({ title: "Add sub-task", label: "Sub-task", placeholder: "Enter a smaller step…", okText: "Add" }, async (text) => {
            await api(`/api/report/task/${tid}/subtask`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, day: currentDay }) });
            loadReport(currentDay);
        });
    });
}

// ---- custom date picker ----
let dpView = null;   // {y, m} month currently shown in the popover
function updateDatePicker(iso) {
    const d = new Date(iso + "T00:00:00");
    $("#dpLabel").textContent = d.toLocaleDateString(undefined, { month: "short", day: "2-digit", year: "numeric" });
    dpView = { y: d.getFullYear(), m: d.getMonth() };
    if (!$("#dpPop").hidden) renderPicker();
}
function renderPicker() {
    if (!dpView) { const d = new Date(); dpView = { y: d.getFullYear(), m: d.getMonth() }; }
    const { y, m } = dpView;
    const first = new Date(y, m, 1);
    const startDow = first.getDay();
    const days = new Date(y, m + 1, 0).getDate();
    $("#dpTitle").textContent = first.toLocaleDateString(undefined, { month: "long", year: "numeric" });
    const iso = dd => `${y}-${String(m + 1).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
    let cells = "";
    for (let i = 0; i < startDow; i++) cells += `<span class="dp-day empty"></span>`;
    for (let dd = 1; dd <= days; dd++) {
        const di = iso(dd), cls = ["dp-day"];
        if (di === currentDay) cls.push("sel");
        if (di === cachedToday) cls.push("today");
        if (reportDays.includes(di)) cls.push("has");
        cells += `<button type="button" class="${cls.join(" ")}" data-dp="${di}">${dd}</button>`;
    }
    $("#dpGrid").innerHTML = cells;
    $("#dpGrid").querySelectorAll("[data-dp]").forEach(b => b.onclick = () => { closePicker(); loadReport(b.dataset.dp); });
}
function openPicker() { $("#dpPop").hidden = false; renderPicker(); }
function closePicker() { $("#dpPop").hidden = true; }
$("#dpBtn").addEventListener("click", e => { e.stopPropagation(); $("#dpPop").hidden ? openPicker() : closePicker(); });
$("#dpPop").addEventListener("click", e => e.stopPropagation());
document.addEventListener("click", () => { if (!$("#dpPop").hidden) closePicker(); });
$("#dpPrevM").addEventListener("click", e => { e.stopPropagation(); if (--dpView.m < 0) { dpView.m = 11; dpView.y--; } renderPicker(); });
$("#dpNextM").addEventListener("click", e => { e.stopPropagation(); if (++dpView.m > 11) { dpView.m = 0; dpView.y++; } renderPicker(); });

// report controls
$("#rPrev").addEventListener("click", () => {
    const i = reportDays.indexOf(currentDay);
    if (i >= 0 && i < reportDays.length - 1) loadReport(reportDays[i + 1]);
});
$("#rNext").addEventListener("click", () => {
    const i = reportDays.indexOf(currentDay);
    if (i > 0) loadReport(reportDays[i - 1]);
});
$("#rAddTask").addEventListener("click", () => {
    openModal({ title: "Add Task", label: "Task name", placeholder: "What did you work on?", okText: "Add Task", subtasks: true }, async (text, subs) => {
        await api(`/api/report/${currentDay}/task`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, subtasks: subs }) });
        loadReport(currentDay);
    });
});
$("#rRegen").addEventListener("click", async () => {
    const r0 = await api("/api/report/" + currentDay);
    if (r0.edited && !confirm("This report has manual edits. Regenerate and overwrite them with AI?")) return;
    $("#rRegen").innerHTML = icon("sparkle", "ic-sm") + " generating…";
    $("#rRegen").disabled = true;
    const said = await writeReport(currentDay);
    $("#rRegen").innerHTML = icon("sparkle", "ic-sm") + " Regenerate with AI";
    $("#rRegen").disabled = false;
    toast(said);
    loadReport(currentDay);
});
$("#rUpdate").addEventListener("click", () => $("#rRegen").click());
$("#rAddTodo").addEventListener("click", () => {
    openModal({ title: "Add Todo", label: "Todo", placeholder: "What do you need to do?", okText: "Add Todo", subtasks: true }, async (text, subs) => {
        await api("/api/todos", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, day: currentDay, subtasks: subs }) });
        loadReport(currentDay);
    });
});

// ---- TEST tools -----------------------------------------------------------
async function loadTestState() {
    const s = await api("/api/test/state");
    $("#testState").innerHTML = `
        <div class="ts-row"><span>LM Studio</span><b class="${s.lm_online ? "on" : "off"}">${s.lm_online ? "online" : "offline"}</b></div>
        <div class="ts-row"><span>Track regardless of hours</span><b class="${s.ignore_hours ? "on" : "off"}">${s.ignore_hours ? "ON" : "OFF"}</b></div>
        <div class="ts-row"><span>Activity rows today</span><b>${s.activity_count}</b></div>
        <div class="ts-row"><span>Today's report</span><b>${s.has_report ? "generated" : "none yet"}</b></div>
        <div class="ts-row"><span>Reports pending AI upgrade</span><b>${s.pending_upgrades}</b></div>`;
    const hb = $("#tHours");
    hb.classList.toggle("active", s.ignore_hours);
    hb.innerHTML = icon("timer") + (s.ignore_hours ? " Tracking any time" : " Track regardless of hours");
}

document.addEventListener("click", async (e) => {
    // Buttons now contain an <svg>, so a click can land on the icon rather than
    // the button itself — resolve to the owning button before matching.
    const btn = e.target.closest && e.target.closest("button");
    if (!btn) return;
    const id = btn.id;
    if (id === "tSeed") {
        const r = await api("/api/test/seed", { method: "POST" });
        toast(`Seeded ${r.added} sample sessions + todos`);
        loadTestState(); loadToday();
    } else if (id === "tReport") {
        btn.innerHTML = icon("sparkle") + " generating…";
        btn.disabled = true;
        const r = await api("/api/report/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        btn.innerHTML = icon("sparkle") + " Generate report now";
        btn.disabled = false;
        toast("Report generated (" + r.engine + ")");
        loadTestState();
    } else if (id === "tUpgrade") {
        const r = await api("/api/test/upgrade", { method: "POST" });
        toast(r.lm_online ? (r.upgraded.length ? `Upgraded ${r.upgraded.length} report(s)` : "Nothing to upgrade") : "LM Studio is offline");
        loadTestState();
    } else if (id === "tHours") {
        const r = await api("/api/test/ignore-hours", { method: "POST" });
        toast(r.ignore_hours ? "Now tracking regardless of hours" : "Back to normal work hours");
        loadTestState();
    } else if (id === "tClear") {
        if (!confirm("Clear today's activity and report? (To-dos are kept.)")) return;
        await api("/api/test/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        toast("Today's data cleared");
        loadTestState(); loadToday();
    }
});

// ---- PLUGINS ---------------------------------------------------------------
function fmtEventTime(iso, allDay) {
    if (!iso) return "";
    if (allDay) return "All day · " + new Date(iso + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
    return new Date(iso).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

// Brand marks stay as-is (they are the brand); everything else uses the sprite.
// Note the fill is currentColor, not a hardcoded hex, so the mark reads on dark.
const GH_SVG = '<svg viewBox="0 0 16 16" width="20" height="20" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>';
const PLUGIN_ICON = {
    gcal:   '<div class="pg-ic pg-ic-img"><img src="/static/icons/gcal.png" alt="Google Calendar"></div>',
    slack:  `<div class="pg-ic" style="color:var(--c-comm)">${icon("users", "ic-lg")}</div>`,
    notion: '<div class="pg-ic" style="font-weight:700;font-size:17px;font-family:var(--font-mono)">N</div>',
    github: `<div class="pg-ic" style="color:var(--text)">${GH_SVG}</div>`,
    toggl:  `<div class="pg-ic" style="color:var(--c-ai)">${icon("timer", "ic-lg")}</div>`,
};

function closePluginMenu() { const m = document.querySelector(".pg-menu"); if (m) m.remove(); }
function pluginMenu(anchor, items) {
    closePluginMenu();
    const menu = document.createElement("div");
    menu.className = "pg-menu";
    menu.innerHTML = items.map((it, i) => `<button class="pg-menu-item ${it.danger ? "danger" : ""}" data-i="${i}">${esc(it.label)}</button>`).join("");
    document.body.appendChild(menu);
    const r = anchor.getBoundingClientRect();
    menu.style.top = (r.bottom + 6) + "px";
    menu.style.left = (r.right - menu.offsetWidth) + "px";
    menu.querySelectorAll("[data-i]").forEach(b => b.onclick = e => { e.stopPropagation(); closePluginMenu(); items[b.dataset.i].onClick(); });
    setTimeout(() => document.addEventListener("click", closePluginMenu, { once: true }), 0);
}

async function loadPlugins() {
    const plugins = await api("/api/plugins");
    const rows = plugins.map(p => {
        const connected = p.real && p.status && p.status.connected;
        const statusTxt = connected ? "Connected" : "Not Connected";
        const actionTxt = connected ? "Settings" : "Connect";
        return `<div class="pg-row" data-id="${p.id}">
            <div class="pg-left">${PLUGIN_ICON[p.id] || `<div class="pg-ic">${icon("plug", "ic-lg")}</div>`}
                <div class="pg-txt"><div class="pg-name">${esc(p.name)}</div><div class="muted small">${esc(p.desc)}</div></div></div>
            <div class="pg-right">
                <span class="pg-status ${connected ? "on" : "off"}">${statusTxt}</span>
                <button class="btn pg-action" data-act="${p.id}">${actionTxt}</button>
                <button class="pg-kebab" data-keb="${p.id}" aria-label="More options">${icon("dots")}</button>
            </div>
        </div>`;
    }).join("");

    $("#pluginsView").innerHTML = `
        <div class="pg-card">
            <div class="pg-card-head"><h3>Installed Plugins</h3><p class="muted small">Manage and monitor your connected integrations.</p></div>
            <div class="pg-list">${rows}</div>
            <div class="pg-browse" id="pgBrowse">
                <div class="pg-browse-ic">${icon("plus", "ic-lg")}</div>
                <div class="pg-txt"><div class="pg-name">Browse More Plugins</div><div class="muted small">Discover more integrations in our plugin marketplace.</div></div>
                <span class="pg-chev">${icon("chevR")}</span>
            </div>
        </div>
        <div class="pg-soon">
            <div class="pg-left"><span class="pg-soon-ic">${icon("plug", "ic-lg")}</span>
                <div class="pg-txt"><div class="pg-name">More integrations coming soon</div><div class="muted small">We're working on bringing more of your favorite tools to Activity Tracker.</div></div></div>
            <button class="btn" id="pgRequest">Request Integration</button>
        </div>`;

    // actions
    $("#pluginsView").querySelectorAll("[data-act]").forEach(b => b.onclick = () => pluginAction(b.dataset.act, plugins, b));
    $("#pluginsView").querySelectorAll("[data-keb]").forEach(b => b.onclick = e => {
        e.stopPropagation();
        pluginKebab(b.dataset.keb, plugins.find(p => p.id === b.dataset.keb), b);
    });
    $("#pgBrowse").onclick = () => toast("Plugin marketplace coming soon");
    $("#pgRequest").onclick = () => toast("Thanks — your request has been noted!");
}

async function pluginAction(id, plugins, btn) {
    const p = plugins.find(x => x.id === id);
    if (id === "gcal") {
        const connected = p.status && p.status.connected;
        if (connected) {
            document.querySelector('.navitem[data-tab="meetings"]').click();   // Settings -> view calendar
        } else if (p.status && !p.status.configured) {
            toast("Add client_secret.json to data/ first (see setup steps).");
        } else {
            btn.textContent = "Opening browser…"; btn.disabled = true;
            const r = await api("/api/plugins/gcal/connect", { method: "POST" });
            toast(r.ok ? "Google Calendar connected" : (r.error || "Connect failed"));
            loadPlugins();
        }
    } else {
        toast(`${p.name} integration is coming soon`);
    }
}

function pluginKebab(id, p, anchor) {
    if (id === "gcal" && p.status && p.status.connected) {
        pluginMenu(anchor, [
            { label: "Open Meetings", onClick: () => document.querySelector('.navitem[data-tab="meetings"]').click() },
            { label: "Refresh", onClick: loadPlugins },
            { label: "Disconnect", danger: true, onClick: async () => { await api("/api/plugins/gcal/disconnect", { method: "POST" }); toast("Disconnected"); loadPlugins(); } },
        ]);
    } else {
        pluginMenu(anchor, [{ label: "Coming soon", onClick: () => {} }]);
    }
}

// ---- MEETINGS --------------------------------------------------------------
let mtEvents = [], mtStatus = null, mtFilter = "all", mtSearchStr = "", mtGoogleOn = true, mtView = "agenda";
const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
const startOfDay = d => { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; };
const evStart = ev => new Date(ev.start);
const evEnd = ev => new Date(ev.end || ev.start);
const isPast = ev => evEnd(ev) < new Date();
const tomorrowD = () => { const t = new Date(); t.setDate(t.getDate() + 1); return t; };

const MT_FILTERS = [
    ["all", "All Meetings", () => true, false],
    ["today", "Today", ev => sameDay(evStart(ev), new Date()) && !isPast(ev), true],
    ["tomorrow", "Tomorrow", ev => sameDay(evStart(ev), tomorrowD()), true],
    ["week", "This Week", ev => { const w = new Date(); w.setDate(w.getDate() + 7); return evStart(ev) >= startOfDay(new Date()) && evStart(ev) <= w && !isPast(ev); }, true],
    ["upcoming", "Upcoming", ev => !isPast(ev), true],
    ["past", "Past", isPast, true],
];

function durLabel(ev) {
    if (ev.all_day) return "";
    const m = Math.round((evEnd(ev) - evStart(ev)) / 60000);
    if (m <= 0) return "";
    return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h${m % 60 ? " " + (m % 60) + "m" : ""}`;
}
function statusPill(ev) {
    const now = new Date(), s = evStart(ev);
    if (isPast(ev)) return { text: "Ended", cls: "past" };
    const mins = Math.round((s - now) / 60000);
    if (mins <= 0) return { text: "Now", cls: "now" };
    if (mins < 60) return { text: `In ${mins}m`, cls: "soon" };
    if (sameDay(s, now)) return { text: `In ${Math.floor(mins / 60)}h ${mins % 60}m`, cls: "soon" };
    if (sameDay(s, tomorrowD())) return { text: "Tomorrow", cls: "later" };
    return { text: s.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }), cls: "later" };
}

async function loadMeetings() {
    const d = await api("/api/meetings");
    mtStatus = d.status; mtEvents = d.events || [];
    renderMeetings();
}

function mtVisible() {
    const q = mtSearchStr.toLowerCase();
    const fn = (MT_FILTERS.find(f => f[0] === mtFilter) || MT_FILTERS[0])[2];
    return mtEvents.filter(ev => mtGoogleOn && fn(ev) &&
        (!q || (ev.title || "").toLowerCase().includes(q) || (ev.location || "").toLowerCase().includes(q)));
}

function renderMeetings() {
    // filters with counts
    $("#mtFilters").innerHTML = MT_FILTERS.map(([id, label, fn, count]) => `
        <button class="mt-filter ${id === mtFilter ? "active" : ""}" data-mf="${id}">
            <span>${label}</span>${count ? `<span class="mt-count">${mtEvents.filter(fn).length}</span>` : ""}</button>`).join("");
    $("#mtFilters").querySelectorAll("[data-mf]").forEach(b => b.onclick = () => { mtFilter = b.dataset.mf; renderMeetings(); });

    // calendars
    $("#mtCalList").innerHTML = `
        <div class="mt-cal ${mtGoogleOn ? "on" : ""}" data-cal="google"><span class="mt-cal-dot g"></span><span class="mt-cal-name">Google Calendar</span><span class="mt-cal-check">${mtGoogleOn ? icon("check", "ic-sm") : ""}</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot o"></span><span class="mt-cal-name">Outlook Calendar</span><span class="mt-cal-soon">soon</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot p"></span><span class="mt-cal-name">Personal</span><span class="mt-cal-soon">soon</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot h"></span><span class="mt-cal-name">Project calendar</span><span class="mt-cal-soon">soon</span></div>`;
    const g = $('#mtCalList [data-cal="google"]'); if (g) g.onclick = () => { mtGoogleOn = !mtGoogleOn; renderMeetings(); };

    const now = new Date(), end = new Date(); end.setDate(end.getDate() + 45);
    $("#mtRange").textContent = `${now.toLocaleDateString(undefined, { month: "short", day: "numeric" })} – ${end.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}`;

    if (!mtStatus || !mtStatus.connected) {
        $("#mtAgenda").innerHTML = `<div class="mt-empty">
            <div class="mt-empty-ic">${icon("calendar")}</div>
            <div class="mt-empty-title">Connect your calendar</div>
            <div class="muted">Connect Google Calendar in Plugins to see your meetings here.</div>
            <button class="btn primary" id="mtGoConnect" style="margin-top:14px">Go to Plugins</button></div>`;
        $("#mtGoConnect").onclick = () => document.querySelector('.navitem[data-tab="plugins"]').click();
        $("#mtFoot").textContent = "";
        return;
    }
    if (mtView === "calendar") {
        $("#mtAgenda").innerHTML = `<div class="mt-empty"><div class="mt-empty-ic">${icon("grid")}</div><div class="mt-empty-title">Calendar (month) view</div><div class="muted">Coming soon — using Agenda for now.</div></div>`;
        $("#mtFoot").textContent = ""; return;
    }

    const evs = mtVisible().slice().sort((a, b) => evStart(a) - evStart(b));
    if (mtFilter === "past") evs.reverse();
    const sections = { Today: [], Tomorrow: [], Upcoming: [], Earlier: [] };
    const now2 = new Date(), tm = tomorrowD();
    evs.forEach(ev => {
        const s = evStart(ev);
        if (isPast(ev)) sections.Earlier.push(ev);
        else if (sameDay(s, now2)) sections.Today.push(ev);
        else if (sameDay(s, tm)) sections.Tomorrow.push(ev);
        else sections.Upcoming.push(ev);
    });
    const order = mtFilter === "past" ? ["Earlier"] : ["Today", "Tomorrow", "Upcoming", "Earlier"];
    let html = "";
    order.forEach(sec => {
        const list = sections[sec]; if (!list.length) return;
        const sub = sec === "Today" ? now2 : sec === "Tomorrow" ? tm : null;
        const dateStr = sub ? " · " + sub.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" }) : "";
        html += `<div class="mt-sec"><div class="mt-sec-head">${sec}<span class="muted">${dateStr}</span></div>${list.map(mtCard).join("")}</div>`;
    });
    $("#mtAgenda").innerHTML = html || `<div class="mt-empty"><div class="muted">No meetings match this filter.</div></div>`;
    $("#mtFoot").textContent = `Showing ${evs.length} meeting${evs.length === 1 ? "" : "s"}`;
}

function mtCard(ev) {
    const s = evStart(ev);
    const showDate = !(sameDay(s, new Date()) || sameDay(s, tomorrowD()));
    const time = ev.all_day ? "All day" : s.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    const dateTop = showDate ? `<div class="mt-c-date">${s.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</div>` : "";
    const dur = durLabel(ev), pill = statusPill(ev);
    const meta = [];
    if (ev.meet) meta.push(`${icon("link", "ic-sm")} Google Meet`);
    if (ev.location) meta.push(esc(ev.location));
    const av = (ev.attendees || []).slice(0, 3).map(a => `<span class="mt-av">${esc(a.initial)}</span>`).join("");
    const more = (ev.attendees || []).length > 3 ? `<span class="mt-av more">+${ev.attendees.length - 3}</span>` : "";
    return `<div class="mt-card">
        <div class="mt-time">${dateTop}<div class="mt-c-time">${time}</div>${dur ? `<div class="mt-c-dur">${dur}</div>` : ""}</div>
        <div class="mt-bar"></div>
        <div class="mt-body">
            <div class="mt-c-title">${esc(ev.title)}</div>
            ${meta.length ? `<div class="mt-c-meta">${meta.join(" · ")}</div>` : ""}
            ${av ? `<div class="mt-avs">${av}${more}</div>` : ""}
        </div>
        <span class="mt-pill ${pill.cls}">${esc(pill.text)}</span>
        ${safeUrl(ev.link) ? `<a class="mt-kebab" href="${esc(safeUrl(ev.link))}" target="_blank" rel="noopener" title="Open" aria-label="Open meeting">${icon("link", "ic-sm")}</a>` : ""}
    </div>`;
}

$("#mtSearch").addEventListener("input", e => { mtSearchStr = e.target.value; renderMeetings(); });
$("#mtConnect").addEventListener("click", () => document.querySelector('.navitem[data-tab="plugins"]').click());
document.querySelectorAll(".mt-vt").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll(".mt-vt").forEach(x => x.classList.remove("active"));
    b.classList.add("active"); mtView = b.dataset.view; renderMeetings();
}));


// ---- RESEARCH LINKS -------------------------------------------------------
// Everything rendered here (title, description, site name) came from a
// third-party page, so every field goes through esc() and every href through
// safeUrl() — a saved link is untrusted input that happens to live in our DB.
let lkData = { links: [], categories: [] };

async function loadLinks() {
    try { lkData = await api("/api/links"); } catch (e) { return; }
    renderLinks();
    // A favicon lost to a network blip repairs itself on the next visit. Fired
    // after the first paint so refetching never delays showing the list, and
    // only when something is actually missing. The server rate-limits per link,
    // so a site that simply has no favicon is not re-hit on every visit.
    if (lkData.links.some(l => !l.has_icon)) {
        try {
            const r = await api("/api/links/icons/retry", { method: "POST" });
            if (r && r.fixed) { lkData = r; renderLinks(); }
        } catch (e) { /* offline — try again next time the tab is opened */ }
    }
}

function lkRow(l) {
    const href = safeUrl(l.url);
    const icon = l.has_icon
        ? `<img src="/api/links/${l.id}/icon" alt="" loading="lazy">`
        : `<svg class="ic" aria-hidden="true"><use href="#i-window"/></svg>`;
    // Category moves via a select, mirroring the status dropdown already used
    // in the Work Done table, so re-filing a link needs no separate screen.
    const opts = lkData.categories.map(c =>
        `<option value="${esc(c)}"${c === l.category ? " selected" : ""}>${esc(c)}</option>`).join("");
    const sub = l.description || l.site_name || "";
    // A black-on-transparent favicon (drawn for a light browser tab) is
    // invisible here, so those sit on a light plate. Detected server-side.
    const plate = l.icon_dark ? " on-light" : "";
    return `<div class="lk-row" data-id="${l.id}" draggable="true">
        <span class="lk-ico${plate}">${icon}</span>
        <div class="lk-txt">
            ${href
                ? `<a class="lk-name" href="${esc(href)}" target="_blank" rel="noopener noreferrer" draggable="false">${esc(l.title)}</a>`
                : `<span class="lk-name">${esc(l.title)}</span>`}
            ${sub ? `<div class="lk-desc">${esc(sub)}</div>` : ""}
        </div>
        <select class="lk-cat-sel" data-move="${l.id}" aria-label="Category">${opts}</select>
        <button class="lk-act" data-edit="${l.id}" title="Rename" aria-label="Rename link">
            <svg class="ic ic-sm" aria-hidden="true"><use href="#i-pencil"/></svg></button>
        <button class="lk-act danger" data-del="${l.id}" title="Remove" aria-label="Remove link">
            <svg class="ic ic-sm" aria-hidden="true"><use href="#i-trash"/></svg></button>
    </div>`;
}

function renderLinks() {
    $("#lkCats").innerHTML = lkData.categories
        .map(c => `<option value="${esc(c)}"></option>`).join("");

    if (!lkData.links.length && !lkData.categories.length) {
        $("#linksView").innerHTML =
            `<div class="card"><div class="lk-empty">
                <svg class="ic ic-lg" aria-hidden="true"><use href="#i-link"/></svg>
                <div><div class="lk-empty-t">No links saved yet</div>
                <div class="muted small">Paste a URL above, or start with “New category”.</div></div>
            </div></div>`;
        return;
    }

    // Seed from the declared categories so an empty one still gets a card —
    // that is the whole point of being able to create one up front.
    const groups = new Map(lkData.categories.map(c => [c, []]));
    for (const l of lkData.links) {
        const k = l.category || "Uncategorised";
        if (!groups.has(k)) groups.set(k, []);
        groups.get(k).push(l);
    }
    const cats = [...groups.keys()].sort((a, b) => a.localeCompare(b));
    $("#linksView").innerHTML = cats.map((cat, i) => {
        const rows = groups.get(cat);
        return `
        <div class="card lk-group reveal" style="--i:${i}">
            <div class="card-head">
                <div class="card-title">
                    <svg class="ic" aria-hidden="true"><use href="#i-folder"/></svg>
                    <!-- tabindex + Enter mirrors the double-click, so renaming is
                         reachable from the keyboard and not hover/dblclick-only -->
                    <h3 class="lk-cat-name" data-cat="${esc(cat)}" tabindex="0"
                        title="Double-click to rename">${esc(cat)}</h3>
                </div>
                <div class="lk-group-act">
                    <span class="lk-count">${rows.length}</span>
                    <button class="lk-act" data-cat-edit="${esc(cat)}" title="Rename category" aria-label="Rename category ${esc(cat)}">
                        <svg class="ic ic-sm" aria-hidden="true"><use href="#i-pencil"/></svg></button>
                    <button class="lk-act danger" data-cat-del="${esc(cat)}" title="Delete category" aria-label="Delete category ${esc(cat)}">
                        <svg class="ic ic-sm" aria-hidden="true"><use href="#i-trash"/></svg></button>
                </div>
            </div>
            <div class="lk-list">${rows.length
                ? rows.map(lkRow).join("")
                : `<div class="lk-cat-empty muted small">No links here yet — save one with this category.</div>`}</div>
        </div>`;
    }).join("");

    const view = $("#linksView");
    view.querySelectorAll(".lk-cat-name").forEach(h => {
        h.ondblclick = () => startCatRename(h, h.dataset.cat);
        h.onkeydown = (e) => {
            if (e.key === "Enter") { e.preventDefault(); startCatRename(h, h.dataset.cat); }
        };
    });
    view.querySelectorAll("[data-cat-edit]").forEach(b => b.onclick = () => {
        const h = view.querySelector(`.lk-cat-name[data-cat="${CSS.escape(b.dataset.catEdit)}"]`);
        if (h) startCatRename(h, b.dataset.catEdit);
    });
    view.querySelectorAll("[data-cat-del]").forEach(b => b.onclick = async () => {
        const name = b.dataset.catDel;
        const n = (lkData.links || []).filter(l => l.category === name).length;
        if (n && !confirm(`Delete “${name}”?\n\n${n} link(s) will move to Uncategorised — nothing is lost.`)) return;
        const r = await api("/api/links/categories/delete", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name }),
        });
        lkData = r; renderLinks();
        toast(r.moved ? `Category deleted · ${r.moved} link(s) moved` : "Category deleted");
    });
    view.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
        await api(`/api/links/${b.dataset.del}/delete`, { method: "POST" });
        loadLinks();
        toast("Link removed");
    });
    view.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => {
        const l = lkData.links.find(x => String(x.id) === b.dataset.edit);
        if (!l) return;
        openModal({ title: "Rename link", label: "Name", value: l.title, okText: "Save" },
            async (text) => {
                if (!text.trim()) return;
                await api(`/api/links/${l.id}`, {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title: text.trim() }),
                });
                loadLinks();
            });
    });
    view.querySelectorAll("[data-move]").forEach(s => s.onchange = async () => {
        await api(`/api/links/${s.dataset.move}`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ category: s.value }),
        });
        loadLinks();
    });

    // ---- drag a link onto another category ------------------------------
    // Layered on top of the per-row <select>, which stays as the accessible
    // path: dragging is a mouse-only gesture, so it must never be the only way
    // to move a link.
    let dragId = null;
    view.querySelectorAll(".lk-row").forEach(row => {
        row.addEventListener("dragstart", (e) => {
            dragId = row.dataset.id;
            e.dataTransfer.effectAllowed = "move";
            e.dataTransfer.setData("text/plain", dragId);
            row.classList.add("dragging");
        });
        row.addEventListener("dragend", () => {
            dragId = null;
            row.classList.remove("dragging");
            view.querySelectorAll(".lk-group").forEach(g => g.classList.remove("drop-on"));
        });
    });
    view.querySelectorAll(".lk-group").forEach(group => {
        const cat = group.querySelector(".lk-cat-name").dataset.cat;
        group.addEventListener("dragover", (e) => {
            if (!dragId) return;                 // ignore files/text from outside
            e.preventDefault();                  // required to allow the drop
            e.dataTransfer.dropEffect = "move";
            group.classList.add("drop-on");
        });
        group.addEventListener("dragleave", (e) => {
            // relatedTarget is where the pointer went; ignore moves between
            // children of this same card or the highlight flickers.
            if (!group.contains(e.relatedTarget)) group.classList.remove("drop-on");
        });
        group.addEventListener("drop", async (e) => {
            e.preventDefault();
            group.classList.remove("drop-on");
            const id = e.dataTransfer.getData("text/plain") || dragId;
            if (!id) return;
            const link = lkData.links.find(l => String(l.id) === String(id));
            if (!link || link.category === cat) return;      // dropped where it already was
            const r = await api(`/api/links/${id}`, {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ category: cat }),
            });
            lkData = r;
            renderLinks();
            toast(`Moved to “${cat}”`);
        });
    });
}

function lkMessage(text, kind) {
    const el = $("#lkMsg");
    if (!text) { el.hidden = true; return; }
    el.hidden = false;
    el.className = `lk-msg ${kind || ""}`;
    el.textContent = text;
}

$("#lkForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = $("#lkUrl").value.trim();
    if (!url) return;
    const btn = $("#lkSave");
    // The page is fetched server-side and can take a few seconds, so the button
    // reports progress rather than leaving the click feeling ignored.
    btn.disabled = true;
    const label = btn.querySelector("span");
    const original = label.textContent;
    label.textContent = "Fetching…";
    lkMessage("");
    try {
        const r = await api("/api/links", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url, category: $("#lkCat").value.trim() }),
        });
        if (r.error) { lkMessage(r.error, "err"); return; }
        lkData = r;
        renderLinks();
        $("#lkUrl").value = "";
        lkMessage(r.warning || "", "warn");
        toast(r.warning ? "Saved (no page data)" : "Link saved");
    } catch (err) {
        lkMessage("Could not save that link.", "err");
    } finally {
        btn.disabled = false;
        label.textContent = original;
    }
});

/* Inline category rename. Swaps the heading for an input in place rather than
   opening a modal: renaming is a one-word edit and a dialog for it costs more
   attention than the edit itself. Enter commits, Escape reverts, blur commits
   (so clicking away is not a silent data loss). */
function startCatRename(h, current) {
    if (h.querySelector("input")) return;              // already editing
    const input = document.createElement("input");
    input.className = "lk-cat-edit";
    input.value = current;
    input.maxLength = 60;
    input.setAttribute("aria-label", "Category name");
    h.textContent = "";
    h.appendChild(input);
    input.focus();
    input.select();

    let settled = false;
    const finish = async (commit) => {
        if (settled) return;
        settled = true;
        const next = input.value.trim();
        if (!commit || !next || next === current) { renderLinks(); return; }
        const r = await api("/api/links/categories/rename", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ from: current, to: next }),
        });
        if (r.error) { toast(r.error); renderLinks(); return; }
        lkData = r;
        renderLinks();
        toast(`Renamed to “${next}”`);
    };
    input.addEventListener("keydown", (e) => {
        if (e.key === "Enter")  { e.preventDefault(); finish(true); }
        if (e.key === "Escape") { e.preventDefault(); finish(false); }
    });
    input.addEventListener("blur", () => finish(true));
}

$("#lkNewCat").addEventListener("click", () => {
    openModal({ title: "New category", label: "Name", placeholder: "e.g. 3D references",
                okText: "Create" }, async (name) => {
        if (!name.trim()) return;
        const r = await api("/api/links/categories", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: name.trim() }),
        });
        if (r.error) { toast(r.error); return; }
        lkData = r;
        renderLinks();
        $("#lkCat").value = name.trim();        // pre-fill so the next save lands in it
        toast("Category created");
    });
});


// ---- NOTES (LAN capture scratchpad) ---------------------------------------
let ntData = { notes: [], keep: 20 };

let ntSig = null;      // ids of what is currently on screen
let ntTimer = null;

async function loadNotes(force) {
    let d;
    try { d = await api("/api/notes"); } catch (e) { return; }
    const sig = d.notes.map(function (n) { return n.id; }).join(",");
    // Polling must not repaint a list that has not changed: it would fight
    // whatever the user is doing (selecting text, mid-click) several times a
    // minute for no reason.
    if (!force && sig === ntSig) return;
    const arrived = ntSig !== null && d.notes.length
        && d.notes[0] && !(ntData.notes || []).some(function (n) { return n.id === d.notes[0].id; });
    ntSig = sig;
    ntData = d;
    renderNotes();
    if (arrived && d.notes[0].source === "phone") toast("New note from phone");
}

/* The Notes tab is an inbox, so it has to update while it is being looked at
   — a note sent from the phone must appear without the user re-entering the
   tab. Polling is scoped to exactly that: it runs only while this tab is the
   open one and the window is visible, and stops the moment either is false, so
   a dashboard left open all day on Today is not asking for notes at all. */
function ntStartPolling() {
    ntStopPolling();
    ntTimer = setInterval(function () {
        if (document.hidden) return;
        loadNotes();
    }, 3000);
}

function ntStopPolling() {
    if (ntTimer) { clearInterval(ntTimer); ntTimer = null; }
}

function ntWhen(ts) {
    const d = new Date(ts * 1000), diff = (Date.now() - d) / 1000;
    if (diff < 60) return "just now";
    if (diff < 3600) return Math.floor(diff / 60) + "m ago";
    if (diff < 86400) return Math.floor(diff / 3600) + "h ago";
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function renderNotes() {
    $("#ntKeep").textContent = ntData.keep;
    if (!ntData.notes.length) {
        $("#notesView").innerHTML = '<div class="card"><div class="lk-empty">' +
            '<svg class="ic ic-lg" aria-hidden="true"><use href="#i-inbox"/></svg>' +
            '<div><div class="lk-empty-t">Nothing captured yet</div>' +
            '<div class="muted small">Add one above, or open Phone setup to dictate from your phone.</div></div></div></div>';
        return;
    }
    const rows = ntData.notes.map(function (n) {
        return '<div class="nt-row">' +
            '<div class="nt-txt">' + esc(n.text) + '</div>' +
            '<span class="nt-meta">' + esc(n.source) + ' \u00b7 ' + ntWhen(n.created_ts) + '</span>' +
            '<button class="lk-act" data-ntcopy="' + n.id + '" title="Copy" aria-label="Copy note">' +
            '<svg class="ic ic-sm" aria-hidden="true"><use href="#i-file"/></svg></button>' +
            '<button class="lk-act danger" data-ntdel="' + n.id + '" title="Delete" aria-label="Delete note">' +
            '<svg class="ic ic-sm" aria-hidden="true"><use href="#i-trash"/></svg></button></div>';
    }).join("");
    $("#notesView").innerHTML = '<div class="card">' +
        '<div class="card-head"><div class="card-title">' +
        '<svg class="ic" aria-hidden="true"><use href="#i-inbox"/></svg><h3>Captured</h3></div>' +
        '<button class="btn small ghost" id="ntClear">Clear all</button></div>' +
        '<div class="nt-list">' + rows + '</div></div>';

    const v = $("#notesView");
    v.querySelectorAll("[data-ntdel]").forEach(function (b) {
        b.onclick = async function () {
            ntData = await api("/api/notes/" + b.dataset.ntdel + "/delete", { method: "POST" });
            renderNotes(); toast("Note removed");
        };
    });
    v.querySelectorAll("[data-ntcopy]").forEach(function (b) {
        b.onclick = async function () {
            const n = ntData.notes.find(function (x) { return String(x.id) === b.dataset.ntcopy; });
            if (!n) return;
            try { await navigator.clipboard.writeText(n.text); toast("Copied"); }
            catch (e) { toast("Could not copy"); }
        };
    });
    $("#ntClear").onclick = async function () {
        if (!confirm("Remove all captured notes?")) return;
        const r = await api("/api/notes/clear", { method: "POST" });
        ntData = Object.assign({}, ntData, r);
        renderNotes(); toast("Cleared");
    };
}

$("#ntForm").addEventListener("submit", async function (e) {
    e.preventDefault();
    const text = $("#ntText").value.trim();
    if (!text) return;
    const r = await api("/api/notes", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text }),
    });
    if (r.error) { toast(r.error); return; }
    ntData = Object.assign({}, ntData, r);
    $("#ntText").value = "";
    renderNotes();
});

$("#ntPair").addEventListener("click", async function () {
    const box = $("#ntPairBox");
    if (!box.hidden) { box.hidden = true; return; }
    let d;
    try { d = await api("/api/lan/pair"); } catch (e) { return; }
    box.hidden = false;
    box.innerHTML = d.enabled
        ? '<div class="nt-pair-t">Open this on your phone</div>' +
          '<code class="nt-url">' + esc(d.url) + '</code>' +
          '<button class="btn small" id="ntCopyUrl">Copy link</button>' +
          '<div class="muted small nt-pair-h">Same Wi-Fi only. Tap the text box, then the microphone on your phone keyboard.</div>'
        : '<div class="nt-pair-t">Phone capture is off</div>' +
          '<div class="muted small nt-pair-h">The dashboard only listens on this computer. To let your phone reach it, start the app with ' +
          '<code>AI_TODO_LAN=1</code> &mdash; only the capture page is exposed, and it still needs the pairing token.</div>';
    const c = $("#ntCopyUrl");
    if (c) c.onclick = async function () {
        try { await navigator.clipboard.writeText(d.url); toast("Link copied"); }
        catch (e) { toast("Could not copy"); }
    };
});


// Returning to the window should not wait out a poll interval.
document.addEventListener("visibilitychange", function () {
    if (!document.hidden && ntTimer) loadNotes();
});
