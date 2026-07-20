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

let toastTimer;
function toast(msg) {
    let t = $("#toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; t.className = "toast"; document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2200);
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
        <div class="sub-check ${done ? "on" : ""}">${done ? "✓" : ""}</div>
        <input class="sub-input" type="text" placeholder="Enter a sub-task…" value="${esc(text).replace(/"/g, "&quot;")}">
        <button type="button" class="sub-del" title="Remove">✕</button>`;
    const check = row.querySelector(".sub-check");
    check.onclick = () => { const on = check.classList.toggle("on"); check.textContent = on ? "✓" : ""; };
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
document.querySelectorAll(".navitem").forEach(tab => {
    tab.addEventListener("click", () => {
        document.querySelectorAll(".navitem").forEach(t => t.classList.remove("active"));
        document.querySelectorAll(".tabpane").forEach(p => p.classList.remove("active"));
        tab.classList.add("active");
        $("#tab-" + tab.dataset.tab).classList.add("active");
        if (tab.dataset.tab === "today") loadToday();
        if (tab.dataset.tab === "reports") loadDays();
        if (tab.dataset.tab === "test") loadTestState();
        if (tab.dataset.tab === "plugins") loadPlugins();
        if (tab.dataset.tab === "meetings") loadMeetings();
    });
});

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
    const shortModel = s.ai_model ? s.ai_model.split("/").pop() : "";
    $("#subtitle").textContent = fmtDateLine(s.today) + (s.paused ? " · paused" : "");
    const lm = $("#lmStatus");
    if (lm) lm.innerHTML = s.ai_enabled
        ? `<span class="dot on"></span> LM Studio<br><span class="lm-model">${shortModel}</span>`
        : `<span class="dot off"></span> LM Studio<br><span class="lm-model">offline · rule-based</span>`;
    const pb = $("#pauseBtn");
    pb.textContent = s.paused ? "▶ Resume" : "⏸ Pause";
    pb.classList.toggle("active", s.paused);
    $("#autostartBtn").classList.toggle("active", s.autostart);
    $("#autostartBtn").textContent = s.autostart ? "⚙ Autostart ✓" : "⚙ Autostart";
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
$("#genBtn").addEventListener("click", async () => {
    $("#genBtn").textContent = "… generating";
    const r = await api("/api/report/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    $("#genBtn").textContent = "✦ Generate Report";
    toast("Report generated (" + (r.engine || "rule-based") + ")");
    document.querySelector('.navitem[data-tab="reports"]').click();
    await loadDays();
    loadReport(r.day);
});
$("#refreshBtn").addEventListener("click", loadToday);

// ---- TODAY ----------------------------------------------------------------
async function loadToday() {
    const d = await api("/api/today");
    $("#stTotal").textContent = d.total_h;
    $("#stIdle").textContent = d.idle_h;
    $("#stProj").textContent = d.projects.length;
    $("#stApps").textContent = d.by_app.length;

    const max = d.by_category.reduce((m, c) => Math.max(m, c.seconds), 1);
    $("#catBars").innerHTML = d.by_category.length ? d.by_category.map(c => `
        <div class="bar-row">
            <div class="bar-top"><span>${esc(c.label)}</span><span class="muted">${c.human}</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(4, c.seconds / max * 100)}%"></div></div>
        </div>`).join("") : `<div class="empty">No activity tracked yet today.</div>`;

    $("#projList").innerHTML = d.projects.length ? d.projects.map(p => `
        <div class="proj">
            <div><div class="proj-name">${esc(p.project)}</div><div class="proj-app">${esc(p.app)}</div></div>
            <div class="proj-time">${p.human}</div>
        </div>`).join("") : `<div class="empty">Nothing here yet.</div>`;

    $("#timeline").innerHTML = d.timeline.length ? d.timeline.map(t => `
        <div class="tl ${t.idle ? "idle" : ""}">
            <span class="tl-time">${t.start}–${t.end}</span>
            <span class="tl-app">${esc(t.app)}</span>
            <span class="tl-title">${esc(t.project ? t.project + " · " : "")}${esc(t.title)}</span>
            <span class="tl-dur">${t.dur_h}</span>
        </div>`).join("") : `<div class="empty">The timeline will fill in as you work.</div>`;
}

// ---- REPORTS --------------------------------------------------------------
let reportDays = [];        // list of days that have data, newest first
let currentDay = null;
const STATUS_OPTS = [["done", "Done"], ["in_progress", "In Progress"], ["pending", "Pending"]];

function dayLabel(iso, todayIso) {
    const d = new Date(iso + "T00:00:00");
    const t = new Date(todayIso + "T00:00:00");
    const diff = Math.round((t - d) / 86400000);
    if (diff === 0) return "Today";
    if (diff === 1) return "Yesterday";
    return d.toLocaleDateString(undefined, { month: "short", day: "2-digit", year: "numeric" });
}

async function loadDays() {
    reportDays = await api("/api/days");
    const today = cachedToday || (await api("/api/status")).today;
    if (reportDays.length && !reportDays.includes(today)) reportDays.unshift(today);
    if (!reportDays.length) reportDays = [today];

    $("#dayList").innerHTML = reportDays.map(d => `
        <button class="day-item ${d === currentDay ? "active" : ""}" data-day="${d}">
            <span class="di-label">${dayLabel(d, today)}</span>
            <span class="di-date">${d}</span>
        </button>`).join("");
    $("#dayList").querySelectorAll(".day-item").forEach(b =>
        b.onclick = () => loadReport(b.dataset.day));

    // Always reload so todos/tasks changed elsewhere show without a refresh.
    loadReport(reportDays.includes(currentDay) ? currentDay : reportDays[0]);
}

async function loadReport(day) {
    currentDay = day;
    updateDatePicker(day);
    $("#dayList").querySelectorAll(".day-item").forEach(b =>
        b.classList.toggle("active", b.dataset.day === day));

    const r = await api("/api/report/" + day);
    const today = cachedToday || (await api("/api/status")).today;
    $("#rTitle").innerHTML = `${new Date(day + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" })}
        ${r.generated ? '<span class="badge-ok">✓ Generated</span>' : '<span class="badge-muted">Not generated</span>'}`;
    const eng = r.engine ? (r.engine.startsWith("lmstudio:") ? r.engine.split("/").pop() + " (LM Studio)" : r.engine) : "—";
    $("#rMeta").textContent = r.generated
        ? `Generated at ${r.generated_at || "—"} · AI Model: ${eng}` + (r.edited ? " · edited" : "")
        : "No report yet — click Regenerate with AI (or the top Generate Report).";

    // stat cards
    $("#rStats").innerHTML = [
        ["Active Time", r.stats.active], ["Idle / Breaks", r.stats.idle],
        ["Projects Touched", r.stats.projects], ["Apps Used", r.stats.apps]
    ].map(([l, v]) => `<div class="stat"><span class="stat-label">${l}</span><span class="stat-val">${v}</span></div>`).join("");

    renderWorkTable(r.tasks);

    // breakdown
    const maxPct = r.breakdown.reduce((m, b) => Math.max(m, b.seconds), 1);
    $("#rBreakdown").innerHTML = (r.breakdown.length ? r.breakdown.map(b => `
        <div class="bk-row">
            <span class="bk-label">${esc(b.label)}</span>
            <div class="bk-track"><div class="bk-fill" style="width:${Math.max(4, b.seconds / maxPct * 100)}%"></div></div>
            <span class="bk-time">${b.human}</span><span class="bk-pct">${b.pct}%</span>
        </div>`).join("") : `<div class="empty">No activity.</div>`)
        + `<div class="bk-total"><span>Total Active Time</span><b>${r.total_active}</b></div>`;

    // todos for that day (with sub-tasks)
    $("#rTodoCount").textContent = r.todos.length ? `${r.todos_done} of ${r.todos.length} completed` : "";
    $("#rTodos").innerHTML = r.todos.length ? r.todos.map(t => {
        const hasSubs = t.sub_total > 0;
        return `
        <div class="todo-item">
            <div class="todo ${t.done ? "done" : ""}" data-id="${t.id}">
                <div class="checkbox ${t.done ? "on" : ""}" data-rtoggle="${t.id}" data-done="${t.done ? "true" : "false"}" title="Click to ${t.done ? "uncheck" : "check"}">${t.done ? "✓" : ""}</div>
                <button class="wt-expand" data-texp="${t.id}" title="Sub-tasks">${hasSubs ? "▾" : "▸"}</button>
                <span class="todo-text">${esc(t.text)}</span>
                ${hasSubs ? `<span class="wt-prog">${t.sub_done}/${t.sub_total}</span>` : ""}
                ${t.carried && !t.done ? '<span class="tag">Carried over</span>' : ""}
                <button class="del" data-rdel="${t.id}" title="Delete todo">✕</button>
            </div>
            <div class="todo-subs ${hasSubs ? "open" : ""}" data-tsubs="${t.id}">
                ${(t.subtasks || []).map(s => `
                    <div class="wt-sub">
                        <div class="sub-check ${s.done ? "on" : ""}" data-tstoggle="${s.id}" data-tid="${t.id}" data-done="${s.done ? "true" : "false"}">${s.done ? "✓" : ""}</div>
                        <span class="wt-sub-text ${s.done ? "done" : ""}">${esc(s.text)}</span>
                        <button class="sub-del" data-tsdel="${s.id}" title="Remove">✕</button>
                    </div>`).join("")}
                <button class="wt-subadd" data-tsubadd="${t.id}">＋ Add sub-task</button>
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
        b.textContent = subs.classList.toggle("open") ? "▾" : "▸";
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
        $("#workTable").innerHTML = `<div class="empty">No work items yet. Click “Regenerate with AI” or “+ Add Task”.</div>`;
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
                    <button class="wt-expand" data-exp="${t.id}" title="Sub-tasks">${hasSubs ? "▾" : "▸"}</button>
                    <span class="wt-task-text" data-edit="${t.id}">${esc(t.text)}</span>
                    ${hasSubs ? `<span class="wt-prog">${t.sub_done}/${t.sub_total}</span>` : ""}
                </span>
                <span class="wt-status">
                    <select class="status-sel st-${t.status}" data-status="${t.id}">
                        ${STATUS_OPTS.map(([v, l]) => `<option value="${v}" ${v === t.status ? "selected" : ""}>${l}</option>`).join("")}
                    </select>
                </span>
                <span class="wt-act">
                    <button class="ic-btn" data-editbtn="${t.id}" title="Edit">✎</button>
                    <button class="ic-btn danger" data-delbtn="${t.id}" title="Delete">🗑</button>
                </span>
            </div>
            <div class="wt-subs ${hasSubs ? "open" : ""}" data-subs="${t.id}">
                ${(t.subtasks || []).map(s => `
                    <div class="wt-sub">
                        <div class="sub-check ${s.done ? "on" : ""}" data-stoggle="${s.id}" data-done="${s.done ? "true" : "false"}">${s.done ? "✓" : ""}</div>
                        <span class="wt-sub-text ${s.done ? "done" : ""}">${esc(s.text)}</span>
                        <button class="sub-del" data-sdel="${s.id}" title="Remove">✕</button>
                    </div>`).join("")}
                <button class="wt-subadd" data-subadd="${t.id}">＋ Add sub-task</button>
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
        const open = subs.classList.toggle("open");
        b.textContent = open ? "▾" : "▸";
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
    $("#rRegen").textContent = "… generating";
    const r = await api("/api/report/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ day: currentDay }) });
    $("#rRegen").textContent = "✦ Regenerate with AI";
    toast("Regenerated (" + (r.engine || "rule-based") + ")");
    loadReport(currentDay);
});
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
        <div class="ts-row"><span>LM Studio</span><b class="${s.lm_online ? "on" : "off"}">${s.lm_online ? "● online" : "○ offline"}</b></div>
        <div class="ts-row"><span>Track regardless of hours</span><b class="${s.ignore_hours ? "on" : "off"}">${s.ignore_hours ? "ON" : "OFF"}</b></div>
        <div class="ts-row"><span>Activity rows today</span><b>${s.activity_count}</b></div>
        <div class="ts-row"><span>Today's report</span><b>${s.has_report ? "generated" : "none yet"}</b></div>
        <div class="ts-row"><span>Reports pending AI upgrade</span><b>${s.pending_upgrades}</b></div>`;
    const hb = $("#tHours");
    hb.classList.toggle("active", s.ignore_hours);
    hb.textContent = s.ignore_hours ? "⏱ Tracking any time ✓" : "⏱ Track regardless of hours";
}

document.addEventListener("click", async (e) => {
    const id = e.target.id;
    if (id === "tSeed") {
        const r = await api("/api/test/seed", { method: "POST" });
        toast(`Seeded ${r.added} sample sessions + todos`);
        loadTestState(); loadToday();
    } else if (id === "tReport") {
        e.target.textContent = "… generating";
        const r = await api("/api/report/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        e.target.textContent = "✦ Generate report now";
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

const GH_SVG = '<svg viewBox="0 0 16 16" width="20" height="20" fill="#1f1f1f"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>';
const PLUGIN_ICON = {
    gcal: '<div class="pg-ic pg-ic-img"><img src="/static/icons/gcal.png" alt="Google Calendar"></div>',
    slack: '<div class="pg-ic" style="background:#fff">💬</div>',
    notion: '<div class="pg-ic" style="background:#fff;font-weight:800;font-size:17px">N</div>',
    github: `<div class="pg-ic" style="background:#fff">${GH_SVG}</div>`,
    toggl: '<div class="pg-ic" style="background:#e57cd8;color:#fff">⏻</div>',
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
        const actionTxt = connected ? "⚙ Settings" : "Connect";
        return `<div class="pg-row" data-id="${p.id}">
            <div class="pg-left">${PLUGIN_ICON[p.id] || `<div class="pg-ic">🔌</div>`}
                <div class="pg-txt"><div class="pg-name">${esc(p.name)}</div><div class="muted small">${esc(p.desc)}</div></div></div>
            <div class="pg-right">
                <span class="pg-status ${connected ? "on" : "off"}">${statusTxt}</span>
                <button class="btn pg-action" data-act="${p.id}">${actionTxt}</button>
                <button class="pg-kebab" data-keb="${p.id}">⋮</button>
            </div>
        </div>`;
    }).join("");

    $("#pluginsView").innerHTML = `
        <div class="pg-card">
            <div class="pg-card-head"><h3>Installed Plugins</h3><p class="muted small">Manage and monitor your connected integrations.</p></div>
            <div class="pg-list">${rows}</div>
            <div class="pg-browse" id="pgBrowse">
                <div class="pg-browse-ic">＋</div>
                <div class="pg-txt"><div class="pg-name">Browse More Plugins</div><div class="muted small">Discover more integrations in our plugin marketplace.</div></div>
                <span class="pg-chev">›</span>
            </div>
        </div>
        <div class="pg-soon">
            <div class="pg-left"><span class="pg-soon-ic">🧩</span>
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
        <div class="mt-cal ${mtGoogleOn ? "on" : ""}" data-cal="google"><span class="mt-cal-dot g"></span><span class="mt-cal-name">Google Calendar</span><span class="mt-cal-check">${mtGoogleOn ? "✓" : ""}</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot o"></span><span class="mt-cal-name">Outlook Calendar</span><span class="mt-cal-soon">soon</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot p"></span><span class="mt-cal-name">Personal</span><span class="mt-cal-soon">soon</span></div>
        <div class="mt-cal disabled"><span class="mt-cal-dot h"></span><span class="mt-cal-name">Project calendar</span><span class="mt-cal-soon">soon</span></div>`;
    const g = $('#mtCalList [data-cal="google"]'); if (g) g.onclick = () => { mtGoogleOn = !mtGoogleOn; renderMeetings(); };

    const now = new Date(), end = new Date(); end.setDate(end.getDate() + 45);
    $("#mtRange").textContent = `${now.toLocaleDateString(undefined, { month: "short", day: "numeric" })} – ${end.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}`;

    if (!mtStatus || !mtStatus.connected) {
        $("#mtAgenda").innerHTML = `<div class="mt-empty">
            <div class="mt-empty-ic">📅</div>
            <div class="mt-empty-title">Connect your calendar</div>
            <div class="muted">Connect Google Calendar in Plugins to see your meetings here.</div>
            <button class="btn primary" id="mtGoConnect" style="margin-top:14px">Go to Plugins</button></div>`;
        $("#mtGoConnect").onclick = () => document.querySelector('.navitem[data-tab="plugins"]').click();
        $("#mtFoot").textContent = "";
        return;
    }
    if (mtView === "calendar") {
        $("#mtAgenda").innerHTML = `<div class="mt-empty"><div class="mt-empty-ic">▦</div><div class="mt-empty-title">Calendar (month) view</div><div class="muted">Coming soon — using Agenda for now.</div></div>`;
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
    if (ev.meet) meta.push("📹 Google Meet");
    if (ev.location) meta.push("📍 " + esc(ev.location));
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
        ${safeUrl(ev.link) ? `<a class="mt-kebab" href="${esc(safeUrl(ev.link))}" target="_blank" rel="noopener" title="Open">↗</a>` : ""}
    </div>`;
}

$("#mtSearch").addEventListener("input", e => { mtSearchStr = e.target.value; renderMeetings(); });
$("#mtConnect").addEventListener("click", () => document.querySelector('.navitem[data-tab="plugins"]').click());
document.querySelectorAll(".mt-vt").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll(".mt-vt").forEach(x => x.classList.remove("active"));
    b.classList.add("active"); mtView = b.dataset.view; renderMeetings();
}));

