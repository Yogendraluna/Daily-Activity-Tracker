// The Settings screen. Every change saves by itself; a refused one goes back to
// the last saved value and says why. Uses the helpers from app.js.

let setData = null;             // last answer from /api/settings

// Also used by the Review screen.
async function request(url, body) {
    let r, data;
    try {
        r = await fetch(url, body === undefined ? {} : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        data = await r.json();
    } catch {
        throw new Error("The app is not answering. Is it still running?");
    }
    if (!r.ok) throw new Error(data.error || "That could not be saved.");
    return data;
}

const setRequest = (path, body) => request("/api/settings" + path, body);

const saveSetting = async (key, value) => {
    setData = await setRequest("", { key, value });
    return setData;
};

function setMsg(id, text, kind = "") {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text || "";
    el.className = "set-msg" + (kind ? " " + kind : "");
}

// A setting fixed by an environment variable is shown but cannot be changed.
const setLock = (key) => setData.locked[key] ? "disabled" : "";
const setLockNote = (key) => setData.locked[key]
    ? `<div class="set-hint">Set by the environment variable ${esc(setData.locked[key])}</div>` : "";

// Test an AI server address and describe the outcome through `say(text, kind)`.
// Resolves to the models it offers, or null.
async function checkAi(address, btn, say) {
    btn.disabled = true;
    say("Checking…");
    try {
        const r = await setRequest("/test-ai", { url: address });
        say(r.ok ? `Connected. ${r.models.length} model${r.models.length === 1 ? "" : "s"} available.`
                 : r.message, r.ok ? "ok" : "err");
        return r.ok ? r.models : null;
    } catch (e) {
        say(e.message, "err");
        return null;
    } finally {
        btn.disabled = false;
    }
}

// Save an edit to the saved folder list: see renderFolderEditor.
async function saveFolders(edit) {
    const { values } = await setRequest("");
    return (await saveSetting("project_roots", edit(values.project_roots))).roots;
}

async function setAutostart() {
    const r = await fetch("/api/autostart/toggle", { method: "POST" });
    return (await r.json()).autostart;
}

// ---- project folders ---------------------------------------------------------
// Also used by the setup screen. `onChange(edit)` applies `edit`, a function from
// the saved list to the new one, and resolves to the folders as described by the
// server, or throws an Error to show. An edit rather than a list, because the
// list on screen can be out of date by the time it is used.
function renderFolderEditor(el, roots, onChange) {
    const kinds = [["children", "Each folder inside is a project"],
                   ["single", "This folder is one project"]];
    const found = (r) => {
        if (r.missing) return `<span class="set-warn">This folder can't be found right now. It will work again when its drive is connected.</span>`;
        if (r.kind === "single") return "Project: " + esc(r.projects[0]);
        if (!r.projects.length) return "No project folders inside yet.";
        return "Projects: " + r.projects.map(esc).join(", ");
    };
    el.innerHTML = `
        <div class="set-folders">${roots.map((r, i) => `
            <div class="set-folder">
                <div class="set-folder-main">
                    <div class="set-path" title="${esc(r.path)}">${esc(r.path)}</div>
                    <div class="set-hint">${found(r)}</div>
                </div>
                <select class="set-input" data-kind="${i}" aria-label="How ${esc(r.path)} is organised">
                    ${kinds.map(([k, t]) => `<option value="${k}" ${k === r.kind ? "selected" : ""}>${t}</option>`).join("")}
                </select>
                <button type="button" class="btn small" data-remove="${i}" aria-label="Remove ${esc(r.path)}">${icon("trash", "ic-sm")} Remove</button>
            </div>`).join("") || `<div class="set-hint">No project folders yet. Without them, projects are guessed from window titles.</div>`}
        </div>
        <div class="set-add">
            <button type="button" class="btn" data-browse>${icon("folder", "ic-sm")} Add folder</button>
            <form data-paste>
                <input class="set-input" type="text" placeholder="or paste a folder path" aria-label="Folder path" autocomplete="off" spellcheck="false">
                <button class="btn" type="submit">Add</button>
            </form>
        </div>
        <div class="set-msg" role="status" data-msg></div>`;

    const say = (text, kind = "") => {
        const m = el.querySelector("[data-msg]");
        m.textContent = text; m.className = "set-msg" + (kind ? " " + kind : "");
    };
    const lock = (on) => el.querySelectorAll("button, input, select").forEach(c => { c.disabled = on; });
    const apply = async (edit, focus) => {
        lock(true);
        try {
            const saved = await onChange(edit);
            renderFolderEditor(el, saved, onChange);
            (el.querySelector(focus) || el.querySelector("[data-browse]")).focus();
        } catch (e) {
            lock(false);
            el.querySelectorAll("[data-kind]").forEach(s => { s.value = roots[+s.dataset.kind].kind; });
            say(e.message, "err");
        }
    };
    const add = (path) => apply(list => [...list, { path, kind: "children" }],
                                `[data-kind="${roots.length}"]`);

    el.querySelectorAll("[data-kind]").forEach(s => s.addEventListener("change", () => {
        const { path } = roots[+s.dataset.kind], kind = s.value;
        apply(list => list.map(r => r.path === path ? { path, kind } : r),
              `[data-kind="${s.dataset.kind}"]`);
    }));
    el.querySelectorAll("[data-remove]").forEach(b => b.addEventListener("click", () => {
        const { path } = roots[+b.dataset.remove];
        apply(list => list.filter(r => r.path !== path), "[data-browse]");
    }));
    el.querySelector("[data-paste]").addEventListener("submit", (e) => {
        e.preventDefault();
        const path = e.target.querySelector("input").value.trim();
        if (path) add(path);
    });
    el.querySelector("[data-browse]").addEventListener("click", async () => {
        lock(true);
        say("Choose a folder in the window that opened.");
        try {
            const { path } = await setRequest("/pick-folder", {});
            say("");
            if (path) await add(path); else lock(false);
        } catch (err) {
            lock(false);
            say(err.message, "err");
        }
    });
}

// ---- the screen --------------------------------------------------------------
// Typing in a time or number field passes through values nobody meant ("1:30"
// on the way to "18:30"), so wait for a pause or for focus to leave.
function onSettled(input, save) {
    let timer = null, last = input.value;
    const go = () => {
        clearTimeout(timer);
        if (input.value === last) return;
        last = input.value;
        save();
    };
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(go, 1500); });
    input.addEventListener("blur", go);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    return () => { last = input.value; };       // call after changing the value in code
}

function fillModels(models) {
    const sel = $("#setModel"), current = setData.values.ai_model;
    const all = [...new Set([...(current ? [current] : []), ...models])];
    sel.innerHTML = `<option value="">Automatic</option>` +
        all.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    sel.value = current;
}

async function testAi() {
    const models = await checkAi($("#setUrl").value, $("#setTest"),
                                 (text, kind) => setMsg("setTestMsg", text, kind));
    if (models && $("#setModel")) fillModels(models);
}

async function loadSettings() {
    const view = $("#settingsView");
    try {
        setData = await setRequest("");
    } catch (e) {
        view.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
        return;
    }
    const card = (name, ic, body) => `
        <div class="card"><div class="card-head"><h3 class="card-title">${icon(ic)} ${name}</h3></div>${body}</div>`;

    view.innerHTML = card("Tracking", "clock", `
        <div class="set-row" role="radiogroup" aria-labelledby="setFromLabel">
            <div class="set-label" id="setFromLabel">When to track</div>
            <div class="set-ctl">
                <label class="set-radio"><input type="radio" name="setFrom" value="from" ${setLock("track_from")}> From</label>
                <input id="setFromTime" class="set-input" type="time" aria-label="Start time" ${setLock("track_from")}>
                <label class="set-radio"><input type="radio" name="setFrom" value="all" ${setLock("track_from")}> All day</label>
                ${setLockNote("track_from")}
            </div>
        </div>
        <div class="set-row">
            <label class="set-label" for="setIdle">Count as a break after</label>
            <div class="set-ctl">
                <input id="setIdle" class="set-input set-num" type="number" min="1" max="60" step="1" ${setLock("idle_minutes")}>
                <span>minutes without keyboard or mouse</span>
                ${setLockNote("idle_minutes")}
            </div>
        </div>
        <div id="setTrackMsg" class="set-msg" role="status"></div>`)
    + card("Project folders", "folder", `
        <p class="set-hint">Files you save in these folders tell the app which project you are working on.</p>
        <div id="setFolders"></div>`)
    + card("Rules", "list", `
        <p class="set-hint">What the app learned from your corrections on the Review screen.</p>
        <div id="setRules" tabindex="-1"></div>`)
    + card("Reports", "file", `
        <div class="set-row">
            <label class="set-label" for="setReport">Write my report at</label>
            <div class="set-ctl">
                <input id="setReport" class="set-input" type="time" ${setLock("report_time")}>
                ${setLockNote("report_time")}
                <div class="set-hint">If today's report is already written, a new time starts tomorrow.</div>
            </div>
        </div>
        <div class="set-row">
            <label class="set-label" for="setAi">Write reports with AI</label>
            <div class="set-ctl">
                <input id="setAi" class="set-switch" type="checkbox" role="switch" ${setLock("ai_enabled")}>
                <span class="set-hint">Uses LM Studio on this PC. When it's off, you get a simple report.</span>
            </div>
        </div>
        <div id="setAiFields">
            <div class="set-row">
                <label class="set-label" for="setUrl">Server address</label>
                <div class="set-ctl">
                    <input id="setUrl" class="set-input set-wide" type="text" autocomplete="off" spellcheck="false" ${setLock("ai_url")}>
                    <button id="setTest" class="btn" type="button">Test connection</button>
                    ${setLockNote("ai_url")}
                    <div id="setRemote" class="set-warn" hidden>Your activity text will be sent to this address.</div>
                    <div id="setTestMsg" class="set-msg" role="status"></div>
                </div>
            </div>
            <div class="set-row">
                <label class="set-label" for="setModel">Model</label>
                <div class="set-ctl">
                    <select id="setModel" class="set-input set-wide" ${setLock("ai_model")}></select>
                    ${setLockNote("ai_model")}
                </div>
            </div>
        </div>
        <div id="setReportMsg" class="set-msg" role="status"></div>`)
    + card("App", "settings", `
        <div class="set-row">
            <label class="set-label" for="setAuto">Start with Windows</label>
            <div class="set-ctl"><input id="setAuto" class="set-switch" type="checkbox" role="switch"></div>
        </div>
        <div class="set-row">
            <div class="set-label">First-time setup</div>
            <div class="set-ctl"><button id="setAgain" class="btn" type="button">Run setup again</button></div>
        </div>
        <div id="setAppMsg" class="set-msg" role="status"></div>`);
    $("#setAgain").addEventListener("click", () => openSetup(true));

    const from = $("#setFromTime"), idle = $("#setIdle"), report = $("#setReport"),
          ai = $("#setAi"), url = $("#setUrl"), model = $("#setModel"), auto = $("#setAuto");
    const radios = [...view.querySelectorAll('[name="setFrom"]')];
    let settled = {};

    // Put controls back to what is saved: one setting's, or all of them. A save
    // must only touch its own, since another field may be mid-edit.
    const show = (only) => {
        const v = setData.values;
        const controls = {
            track_from() {
                radios.forEach(r => { r.checked = (r.value === "all") === (v.track_from === null); });
                from.disabled = v.track_from === null || !!setData.locked.track_from;
                if (v.track_from !== null) from.value = v.track_from;
                else if (!from.value) from.value = "09:00";
            },
            idle_minutes() { idle.value = v.idle_minutes; },
            report_time() { report.value = v.report_time; },
            ai_enabled() { ai.checked = v.ai_enabled; $("#setAiFields").hidden = !v.ai_enabled; },
            ai_url() { url.value = v.ai_url; $("#setRemote").hidden = !setData.ai_remote; },
            ai_model() { model.value = v.ai_model; },
        };
        for (const key of only ? [only] : Object.keys(controls)) {
            controls[key]();
            if (settled[key]) settled[key]();
        }
    };
    const save = async (key, value, msgId) => {
        try {
            await saveSetting(key, value);
            setMsg(msgId, "Saved.", "ok");
            return true;
        } catch (e) {
            setMsg(msgId, e.message, "err");
            return false;
        } finally {
            show(key);
            if (key.startsWith("ai_")) loadStatus();
        }
    };

    fillModels([]);
    show();
    settled = {
        track_from: onSettled(from, () => save("track_from", from.value, "setTrackMsg")),
        idle_minutes: onSettled(idle, () => save("idle_minutes", idle.valueAsNumber, "setTrackMsg")),
        report_time: onSettled(report, () => save("report_time", report.value, "setReportMsg")),
        ai_url: onSettled(url, () => { setMsg("setTestMsg", ""); save("ai_url", url.value, "setReportMsg"); }),
    };
    radios.forEach(r => r.addEventListener("change", () =>
        save("track_from", r.value === "all" ? null : from.value || "09:00", "setTrackMsg")));
    ai.addEventListener("change", async () => {
        if (await save("ai_enabled", ai.checked, "setReportMsg") && ai.checked) testAi();
    });
    model.addEventListener("change", () => save("ai_model", model.value, "setReportMsg"));
    $("#setTest").addEventListener("click", testAi);

    auto.checked = setData.autostart;
    auto.addEventListener("change", async () => {
        const want = auto.checked;
        try {
            auto.checked = await setAutostart();
            setMsg("setAppMsg", auto.checked === want ? "Saved." : "Windows did not accept the change.",
                   auto.checked === want ? "ok" : "err");
        } catch {
            auto.checked = !want;
            setMsg("setAppMsg", "The app is not answering. Is it still running?", "err");
        }
        loadStatus();
    });

    loadRules();
    const box = $("#setFolders");
    renderFolderEditor(box, setData.roots, async (edit) => {
        const roots = await saveFolders(edit);
        if (!box.isConnected) loadSettings();   // redrawn while the folder window was open
        return roots;
    });
}
