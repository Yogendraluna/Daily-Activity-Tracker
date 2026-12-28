// The Review screen, its edit panel, and the rules list in Settings. Uses the
// helpers from app.js and request() from settings.js.

let rvDay = null;               // the day shown; null = today, also after midnight
let rvData = null;              // last answer for that day
let rvOpen = new Set();         // entry ids of the expanded blocks, plus "quick"
let rvLoad = 0;                 // newest request, so a slow older one is ignored
let rvWantRule = null;          // rule to point out once the rules list is drawn

const rvToday = () => {
    const d = new Date();
    return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};
const rvShift = (day, by) => {
    const d = new Date(day + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + by);
    return d.toISOString().slice(0, 10);
};
const rvClock = (ts) => new Date(ts * 1000).toTimeString().slice(0, 5);
const rvDur = (s) => {
    if (s < 60) return `${Math.round(s)}s`;
    const m = Math.round(s / 60);
    return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`;
};
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// ---- the day -----------------------------------------------------------------
async function loadReview(day) {
    if (day) rvDay = day >= rvToday() ? null : day;
    const mine = ++rvLoad, want = rvDay || rvToday();
    try {
        const data = await request("/api/review/" + want);
        if (mine === rvLoad) { rvData = data; rvRender(); }
    } catch (e) {
        if (mine === rvLoad) $("#reviewView").innerHTML = `<div class="empty">${esc(e.message)}</div>`;
    }
}

// An answer to a change made on `day`; the user may have moved on since.
function rvShow(data) {
    if (rvData && data.day !== rvData.day) return;
    rvLoad++;
    rvData = data;
    rvRender();
}

function rvMarker(b) {
    if (b.origin === "correction") return `<span class="badge-ok">Corrected</span>
        <button class="btn small ghost" type="button" data-reset>Reset to original</button>`;
    if (b.origin === "rule") return `<button class="btn small ghost" type="button" data-rule="${b.rule_id}">Set by a rule</button>`;
    return "";
}

function rvRow(b, key, sub) {
    const more = sub ? b.title : b.apps.length > 1 ? "with " + b.apps.slice(1).join(", ") : "";
    const name = b.is_idle ? "Away" : b.app;
    const kind = b.is_idle ? rvAway(b) : b.category || "Other";
    const what = b.project ? `${esc(b.project)}<span class="rv-more">${esc(kind)}${b.is_work || b.is_idle ? "" : " · not work"}</span>`
        : b.is_idle ? esc(kind)
        : `<span class="none">No project</span><span class="rv-more">${esc(kind)}${b.is_work ? "" : " · not work"}</span>`;
    const open = !sub && rvIsOpen(b);
    return `
        <div class="rv-row ${sub ? "sub" : ""} ${b.is_idle ? "away" : ""}" data-key="${key}">
            <span class="rv-flag">${b.attention ? `<span title="Could use a look" role="img" aria-label="Could use a look">!</span>` : ""}</span>
            <span class="rv-time">${rvClock(b.start_ts)}–${rvClock(b.end_ts)}</span>
            <span class="rv-main">${esc(name)}${more ? `<span class="rv-more">${esc(more)}</span>` : ""}</span>
            <span class="rv-dur">${rvDur(b.seconds)}</span>
            <span class="rv-proj">${what}</span>
            <span class="rv-acts">${rvMarker(b)}
                ${!sub && b.entries > 1 ? `<button class="btn small ghost" type="button" data-expand aria-expanded="${open}">${open ? "Hide" : "Show"} ${b.entries} entries</button>` : ""}
                <button class="btn small" type="button" data-edit aria-label="Edit ${esc(name)}, ${rvClock(b.start_ts)}">Edit</button>
            </span>
        </div>
        ${open ? b.items.map((it, i) => rvRow(it, `${key}.${i}`, true)).join("") : ""}`;
}

// Time away has the category "Idle" until the user gives it another one.
const rvAway = (b) => b.category === "Idle" ? "Break" : b.category;
const rvIsOpen = (b) => b.entries > 1 && rvOpen.has(b.ids[0]);

// "3" is a block, "3.1" an entry in it, "q.1" a quick switch.
function rvFind(key) {
    const [b, i] = key.split(".");
    if (b === "q") return rvData.quick.items[i];
    return i === undefined ? rvData.blocks[b] : rvData.blocks[b].items[i];
}
const rvIds = (b) => b.ids || [b.id];

function rvRender() {
    const d = rvData, q = d.quick, live = d.live, today = rvToday();
    const quickOpen = rvOpen.has("quick");
    const some = d.blocks.length || q.entries || live;
    const title = new Date(d.day + "T00:00:00").toLocaleDateString(undefined,
        { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    $("#reviewView").innerHTML = `
        <div class="rv-head">
            <h2>${esc(title)}</h2>
            <span class="rv-nav"><button class="btn small" type="button" id="rvPrev" aria-label="Previous day">${icon("chevL", "ic-sm")}</button>
            <input id="rvDate" class="set-input" type="date" aria-label="Day" min="1990-01-01" max="${today}" value="${d.day}">
            <button class="btn small" type="button" id="rvNext" aria-label="Next day" ${d.day >= today ? "disabled" : ""}>${icon("chevR", "ic-sm")}</button></span>
            ${some ? `<label class="set-radio"><input id="rvDone" type="checkbox" ${d.reviewed ? "checked" : ""}> Mark day as reviewed</label>` : ""}
        </div>
        ${!some ? `<div class="card"><div class="empty">Nothing recorded on this day.</div></div>` : `
        <p class="rv-sum">${d.attention ? plural(d.attention, "block", "blocks") + " could use a look: a longer stretch of work without a project."
                                        : "Nothing needs a look."}</p>
        <div class="card">
            ${d.blocks.map((b, i) => rvRow(b, String(i))).join("")}
            ${q.entries ? `<div class="rv-row"><span></span><span></span>
                <span class="rv-main">Quick switches</span><span class="rv-dur">${rvDur(q.seconds)}</span>
                <span class="rv-proj"><span class="rv-more">Short moments, together</span></span>
                <span class="rv-acts"><button class="btn small ghost" type="button" data-quick aria-expanded="${quickOpen}">${quickOpen ? "Hide" : "Show"} ${plural(q.entries, "entry", "entries")}</button></span></div>` : ""}
            ${quickOpen ? q.items.map((it, i) => rvRow(it, "q." + i, true)).join("") : ""}
            ${live ? `<div class="rv-row live"><span></span><span class="rv-time">${rvClock(live.start_ts)}–now</span>
                <span class="rv-main">${esc(live.is_idle ? "Away" : live.app)}<span class="rv-more">${esc(live.title)}</span></span>
                <span class="rv-dur">${rvDur(live.seconds)}</span>
                <span class="rv-proj">${esc(live.project || (live.is_idle ? "Break" : "No project"))}</span>
                <span class="rv-acts muted small">In progress</span></div>` : ""}
        </div>`}`;
}

let rvTyping = false;
async function rvPick(refocus) {
    const box = $("#rvDate");
    rvTyping = false;
    if (!box || !box.value || box.value === rvData.day) return;
    if (!box.checkValidity()) { box.value = rvData.day; return; }
    await loadReview(box.value);
    if (refocus && $("#rvDate")) $("#rvDate").focus();
}
$("#reviewView").addEventListener("keydown", (e) => {
    if (e.target.id !== "rvDate") return;
    if (e.key === "Enter") rvPick(true);
    else if (e.key !== "Tab") rvTyping = true;
});
$("#reviewView").addEventListener("pointerdown", (e) => { if (e.target.id === "rvDate") rvTyping = false; });
$("#reviewView").addEventListener("focusout", (e) => { if (e.target.id === "rvDate" && rvTyping) rvPick(); });

$("#reviewView").addEventListener("change", async (e) => {
    // While a date is typed, every key can give a valid but unfinished date.
    if (e.target.id === "rvDate" && !rvTyping) rvPick();
    if (e.target.id === "rvDone") {
        const box = e.target, day = rvData.day;
        try {
            const on = (await request(`/api/review/${day}/reviewed`, { on: box.checked })).reviewed;
            box.checked = on;
            if (rvData.day === day) rvData.reviewed = on;
        } catch (err) { box.checked = !box.checked; toast(err.message); }
    }
});

$("#reviewView").addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "rvPrev" || b.id === "rvNext") {
        await loadReview(rvShift($("#rvDate").value || rvData.day, b.id === "rvPrev" ? -1 : 1));
        const again = document.getElementById(b.id);
        if (again) (again.disabled ? $("#rvPrev") : again).focus();
        return;
    }
    if ("quick" in b.dataset) {
        rvOpen.has("quick") ? rvOpen.delete("quick") : rvOpen.add("quick");
        rvRender();
        $("[data-quick]").focus();
        return;
    }
    if (b.dataset.rule) return openRule(Number(b.dataset.rule));
    const row = b.closest("[data-key]");
    if (!row) return;
    const key = row.dataset.key, block = rvFind(key);
    if ("expand" in b.dataset) {
        const open = rvIsOpen(block);
        block.ids.forEach(id => open ? rvOpen.delete(id) : rvOpen.add(id));
        rvRender();
        $(`[data-key="${key}"] [data-expand]`).focus();
    } else if ("reset" in b.dataset) {
        b.disabled = true;
        const ids = rvIds(block);
        try {
            rvShow(await request(`/api/review/${rvData.day}/reset`, { ids }));
            const now = rvData.blocks.concat(rvData.quick.items).find(x => rvIds(x).includes(ids[0]));
            toast(now && now.origin === "rule" ? "Your correction was removed. A rule still sets this."
                                               : "Back to the original.");
            rvFocus(ids);
        } catch (err) { b.disabled = false; toast(err.message); }
    } else if ("edit" in b.dataset) openEdit(block);
});

// Put the keyboard back on the block that now holds these entries.
function rvFocus(ids) {
    const i = rvData.blocks.findIndex(b => b.ids.includes(ids[0]));
    const el = $(i >= 0 ? `[data-key="${i}"] [data-edit]` : "[data-quick]");
    if (el) el.focus();
}

async function rvUndo(day, saved) {
    try {
        rvShow(await request("/api/review/undo",
            { day, correction_id: saved.correction_id, rule_id: saved.rule_id }));
        toast("Undone.");
    } catch (e) { toast(e.message); }
}

// ---- the panel ---------------------------------------------------------------
const rvBox = $("#rvDialog");
let rvClosed = null;            // what to do when the panel closes
rvBox.addEventListener("close", () => { const f = rvClosed; rvClosed = null; if (f) f(); });

function openPanel(html) {
    rvBox.innerHTML = html;
    if (!rvBox.open) rvBox.showModal();
}
const rvBusy = (on) => rvBox.querySelectorAll(".modal-actions .btn").forEach(b => { b.disabled = on; });

const rvLists = () => `
    <datalist id="rvProjects">${rvData.projects.map(p => `<option value="${esc(p)}">`).join("")}</datalist>
    <datalist id="rvCats">${rvData.categories.map(c => `<option value="${esc(c)}">`).join("")}</datalist>`;

function openEdit(b) {
    const day = rvData.day, ids = rvIds(b), nonWork = rvData.non_work;
    const what = b.is_idle ? "Away" : b.app;
    openPanel(`
        <form id="rvForm" novalidate>
            <h3 id="rvTitle">Edit ${esc(what)}, ${rvClock(b.start_ts)}–${rvClock(b.end_ts)}</h3>
            <p class="set-hint">${ids.length > 1 ? `Changes all ${ids.length} entries in this block.` : esc(b.title || "")}</p>
            <div class="set-row"><label class="set-label" for="rvProject">Project</label><div class="set-ctl">
                <input id="rvProject" class="set-input" list="rvProjects" maxlength="80" autocomplete="off" placeholder="No project" value="${esc(b.project)}">
                <button id="rvNone" class="btn small" type="button" aria-pressed="false">No project</button></div></div>
            <div class="set-row"><label class="set-label" for="rvCat">Category</label><div class="set-ctl">
                <input id="rvCat" class="set-input" list="rvCats" maxlength="80" autocomplete="off" value="${esc(b.is_idle && b.category === "Idle" ? "" : b.category)}" ${b.is_idle ? 'placeholder="Break"' : ""}></div></div>
            <div class="set-row"><label class="set-label" for="rvWork">Counts as work</label><div class="set-ctl">
                <input id="rvWork" class="set-switch" type="checkbox" role="switch" ${b.is_work ? "checked" : ""}>
                ${b.is_idle ? `<span class="set-hint">Turn on for a meeting or call away from the PC. It then counts as active time.</span>` : ""}</div></div>
            <div id="rvMsg" class="set-msg" role="alert"></div>
            <div class="modal-actions">
                <button class="btn" type="button" data-close>Cancel</button>
                <button class="btn primary" type="submit">Save</button>
            </div>${rvLists()}
        </form>`);
    const project = $("#rvProject"), cat = $("#rvCat"), work = $("#rvWork"), none = $("#rvNone");
    const cat0 = cat.value;
    let noProject = false, workTouched = false, busy = false;
    const setNone = (on) => { noProject = on; none.setAttribute("aria-pressed", on); none.classList.toggle("active", on); };
    none.onclick = () => { project.value = ""; setNone(true); };
    project.oninput = () => setNone(false);
    work.onchange = () => { workTouched = true; };
    // Until it is set by hand, "counts as work" comes from the category.
    cat.oninput = () => { if (b.work_follows && !workTouched) work.checked = !nonWork.includes(cat.value.trim()); };
    rvClosed = () => rvFocus(ids);
    project.focus();

    $("#rvForm").onsubmit = async (e) => {
        e.preventDefault();
        if (busy) return;
        const changes = {}, name = project.value.trim();
        if (noProject || name !== (b.project || "")) changes.project = name || null;
        if (cat.value.trim() !== cat0) changes.category = cat.value;
        if (workTouched && work.checked !== b.is_work || workTouched && "category" in changes) changes.is_work = work.checked;
        if (!Object.keys(changes).length) return setMsg("rvMsg", "Nothing was changed.");
        busy = true; rvBusy(true);
        try {
            const saved = await request(`/api/review/${day}/correct`, { ids, changes });
            rvShow(saved);
            if (Object.keys(b.suggest).length) return askRule(day, ids, changes, b.suggest, saved);
            rvBox.close();
            toast("Saved.", { label: "Undo", run: () => rvUndo(day, saved) });
        } catch (err) {
            busy = false; rvBusy(false);
            setMsg("rvMsg", err.message, "err");
        }
    };
}

rvBox.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) rvBox.close(); });

// ---- conditions of a rule ------------------------------------------------------
const RV_CONDITIONS = [["app", "App is"], ["title_contains", "Title contains"],
                       ["site", "Website is"], ["detected_project", "Detected project is"]];

const conditionFields = (cond) => {
    const row = ([k, label]) => `<div class="set-row"><label class="set-label" for="rvC_${k}">${label}</label>
        <div class="set-ctl"><input id="rvC_${k}" class="set-input" maxlength="200" autocomplete="off" value="${esc(cond[k])}"></div></div>`;
    const used = RV_CONDITIONS.filter(([k]) => cond[k]), rest = RV_CONDITIONS.filter(([k]) => !cond[k]);
    return used.map(row).join("")
        + (rest.length ? `<details><summary>More conditions</summary>${rest.map(row).join("")}</details>` : "")
        + `<div id="rvCount" class="set-hint" role="status"></div>`;
};
const readConditions = () => Object.fromEntries(RV_CONDITIONS.map(([k]) => [k, $("#rvC_" + k).value]));

// Keep the number of matches up to date, and `buttons` off without a condition.
function watchConditions(buttons) {
    let timer, latest = 0;
    const count = async () => {
        const mine = ++latest, cond = readConditions(), any = Object.values(cond).some(v => v.trim());
        buttons.forEach(b => { b.disabled = !any; });
        let text = "Fill in at least one condition.";
        if (any) {
            try {
                const n = (await request("/api/rules/preview", { conditions: cond })).matches;
                text = `Matches ${plural(n, "entry", "entries")} in the last 30 days.`;
            } catch (e) { text = e.message; }
        }
        if (mine === latest && $("#rvCount")) $("#rvCount").textContent = text;
    };
    RV_CONDITIONS.forEach(([k]) => { $("#rvC_" + k).oninput = () => { clearTimeout(timer); timer = setTimeout(count, 250); }; });
    count();
}

function askRule(day, ids, changes, suggest, saved) {
    openPanel(`
        <h3 id="rvTitle" tabindex="-1">Saved. Do this every time?</h3>
        <p class="set-hint">The app can make the same change by itself whenever:</p>
        ${conditionFields(suggest)}
        <div id="rvMsg" class="set-msg" role="alert"></div>
        <div class="modal-actions">
            <button class="btn ghost" type="button" id="rvUndoNow">Undo</button>
            <button class="btn" type="button" data-close>Just this once</button>
            <button class="btn" type="button" data-scope="today">Always, from today</button>
            <button class="btn" type="button" data-scope="all">Always, and fix past days</button>
        </div>`);
    $("#rvTitle").focus();
    let busy = false, undoing = false;
    const always = [...rvBox.querySelectorAll("[data-scope]")];
    watchConditions(always);
    rvClosed = () => {
        rvFocus(ids);
        if (!undoing) toast("Saved.", { label: "Undo", run: () => rvUndo(day, saved) });
    };
    $("#rvUndoNow").onclick = async () => {
        if (busy) return;
        busy = undoing = true;
        rvBusy(true);
        await rvUndo(day, saved);
        rvBox.close();
    };
    always.forEach(btn => btn.onclick = async () => {
        if (busy) return;
        busy = true; rvBusy(true);
        try {
            saved = await request(`/api/review/${day}/correct`, { ids, changes, replaces: saved.correction_id,
                rule: { conditions: readConditions(), scope: btn.dataset.scope } });
            rvShow(saved);
            rvBox.close();
        } catch (e) {
            busy = false; rvBusy(false);
            setMsg("rvMsg", e.message, "err");
        }
    });
}

// ---- rules list in Settings ----------------------------------------------------
function openRule(id) {
    rvWantRule = id;
    $('.navitem[data-tab="settings"]').click();
}

async function loadRules() {
    const box = $("#setRules");
    try {
        drawRules((await request("/api/rules")).rules);
    } catch (e) { box.innerHTML = `<div class="set-msg err">${esc(e.message)}</div>`; }
}

function drawRules(rules) {
    const box = $("#setRules");
    if (!box) return;
    box.innerHTML = rules.length ? rules.map(r => `
        <div class="rv-rule" data-id="${r.id}">
            <span>${esc(r.text)}${r.from_day ? `<span class="rv-more">From ${esc(new Date(r.from_day + "T00:00:00").toLocaleDateString())}</span>` : ""}</span>
            <button class="btn small" type="button" data-act="edit">Edit</button>
            <button class="btn small" type="button" data-act="remove">Remove</button>
        </div>`).join("") : `<p class="set-hint">No rules yet. Correct something on the Review screen and choose “Always”.</p>`;
    box.onclick = (e) => {
        const act = e.target.dataset.act;
        if (!act) return;
        const rule = rules.find(r => r.id === Number(e.target.closest("[data-id]").dataset.id));
        act === "edit" ? editRule(rule) : removeRule(rule);
    };
    if (rvWantRule !== null) {
        const el = box.querySelector(`[data-id="${rvWantRule}"]`);
        rvWantRule = null;
        if (!el) return toast("That rule was stopped, so it is no longer listed. You can still correct the entry.");
        el.classList.add("found");
        el.scrollIntoView({ block: "center" });
        el.querySelector("button").focus({ preventScroll: true });
    }
}

function removeRule(rule) {
    openPanel(`
        <h3 id="rvTitle">Remove this rule?</h3>
        <p class="set-hint">${esc(rule.text)}</p>
        <p class="set-hint" style="margin-top:12px"><b>Stop from today:</b> earlier days keep the result.<br>
            <b>Undo everywhere:</b> every day goes back to how it was without the rule. Your own corrections stay.</p>
        <div id="rvMsg" class="set-msg" role="alert"></div>
        <div class="modal-actions">
            <button class="btn" type="button" data-close>Cancel</button>
            <button class="btn" type="button" data-mode="everywhere">Undo everywhere</button>
            <button class="btn" type="button" data-mode="stop">Stop from today</button>
        </div>`);
    rvBox.querySelectorAll("[data-mode]").forEach(b => b.onclick = async () => {
        rvBusy(true);
        try {
            drawRules((await request(`/api/rules/${rule.id}/remove`, { mode: b.dataset.mode })).rules);
            rvBox.close();
            const next = $("#setRules button") || $("#setRules");
            next.focus();
            toast(b.dataset.mode === "stop" ? "Rule stopped from today." : "Rule undone everywhere.");
        } catch (e) { rvBusy(false); setMsg("rvMsg", e.message, "err"); }
    });
}

function editRule(rule) {
    const c = rule.changes, opt = (v, label, on) => `<option value="${v}" ${on ? "selected" : ""}>${label}</option>`;
    const has = "project" in c;
    openPanel(`
        <form id="rvForm" novalidate>
            <h3 id="rvTitle">Edit rule</h3>
            <p class="set-hint">Whenever:</p>
            ${conditionFields(rule.conditions)}
            <p class="set-hint" style="margin-top:12px">Then:</p>
            <div class="set-row"><label class="set-label" for="rvPMode">Project</label><div class="set-ctl">
                <select id="rvPMode" class="set-input">${opt("keep", "Leave as detected", !has)}${opt("none", "No project", has && !c.project)}${opt("set", "Set to…", has && c.project)}</select>
                <input id="rvProject" class="set-input" aria-label="Project name" maxlength="80" autocomplete="off" value="${esc(c.project)}"></div></div>
            <div class="set-row"><label class="set-label" for="rvCat">Category</label><div class="set-ctl">
                <input id="rvCat" class="set-input" maxlength="80" autocomplete="off" placeholder="Leave as detected" value="${esc(c.category)}"></div></div>
            <div class="set-row"><label class="set-label" for="rvWork">Counts as work</label><div class="set-ctl">
                <select id="rvWork" class="set-input">${opt("keep", "Decided by the category", !("is_work" in c))}${opt("yes", "Yes", c.is_work === true)}${opt("no", "No", c.is_work === false)}</select></div></div>
            <div id="rvMsg" class="set-msg" role="alert"></div>
            <div class="modal-actions">
                <button class="btn" type="button" data-close>Cancel</button>
                <button class="btn primary" type="submit">Save</button>
            </div>
        </form>`);
    const mode = $("#rvPMode"), project = $("#rvProject"), save = rvBox.querySelector('[type="submit"]');
    const sync = () => { project.hidden = mode.value !== "set"; };
    mode.onchange = () => { sync(); if (!project.hidden) project.focus(); };
    sync();
    watchConditions([save]);
    $("#rvForm").onsubmit = async (e) => {
        e.preventDefault();
        if (save.disabled) return;
        const changes = {}, work = $("#rvWork").value;
        if (mode.value === "none") changes.project = null;
        if (mode.value === "set") {
            if (!project.value.trim()) return setMsg("rvMsg", "Enter a project name.", "err");
            changes.project = project.value;
        }
        if ($("#rvCat").value.trim()) changes.category = $("#rvCat").value;
        if (work !== "keep") changes.is_work = work === "yes";
        if (!Object.keys(changes).length) return setMsg("rvMsg", "Choose what the rule should change.", "err");
        rvBusy(true);
        try {
            drawRules((await request(`/api/rules/${rule.id}`, { conditions: readConditions(), changes })).rules);
            rvBox.close();
            const first = $("#setRules button");       // the edited rule is now the newest
            if (first) first.focus();
            toast("Rule saved.");
        } catch (err) { rvBusy(false); setMsg("rvMsg", err.message, "err"); }
    };
}
