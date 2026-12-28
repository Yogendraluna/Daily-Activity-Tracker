// First-launch setup: four short steps over the whole page. Nothing is recorded
// until the last one (or Skip). Also opened from Settings, where tracking is
// already on. Uses the helpers from app.js and settings.js.

let suAgain = false;            // opened from Settings, not a first launch
let suStep = 0;
let suWarned = "";              // the remote AI address already warned about
let suReturn = null;            // what had focus before

const suOpen = () => !$("#setup").hidden;

// Called with every status refresh.
function setupStatus(done) {
    if (!done && !suOpen()) openSetup(false);
    else if (done && suOpen() && !suAgain) closeSetup();    // finished in another tab
}

async function openSetup(again) {
    suAgain = again;
    suStep = 0;
    suWarned = "";
    suReturn = document.activeElement;
    $("#setup").hidden = false;
    $(".app").inert = true;                 // keep Tab and clicks inside setup
    await suRender();
}

function closeSetup() {
    $("#setup").hidden = true;
    $("#setup").innerHTML = "";
    $(".app").inert = false;
    if (suReturn && suReturn.isConnected) suReturn.focus();
}

const suSay = (text, kind = "") => setMsg("suMsg", text, kind);

// Each step: its title, its fields, and a save that runs on Next. A save may
// throw an Error to show; the step then stays open.
const SU_STEPS = [
    {
        title: "Welcome",
        body: () => `
            <p>This app notes which app and window you are using, and when.
               It stays on this PC. It does not record keystrokes or screenshots.</p>
            <div class="set-row" role="radiogroup" aria-labelledby="suFromLabel">
                <div class="set-label" id="suFromLabel">When should it track?</div>
                <div class="set-ctl">
                    <label class="set-radio"><input type="radio" name="suFrom" value="from" ${setLock("track_from")}> From</label>
                    <input id="suFromTime" class="set-input" type="time" aria-label="Start time" ${setLock("track_from")}>
                    <label class="set-radio"><input type="radio" name="suFrom" value="all" ${setLock("track_from")}> All day</label>
                    ${setLockNote("track_from")}
                </div>
            </div>
            <div class="set-row">
                <label class="set-label" for="suReport">Write my report at</label>
                <div class="set-ctl">
                    <input id="suReport" class="set-input" type="time" ${setLock("report_time")}>
                    ${setLockNote("report_time")}
                </div>
            </div>`,
        ready() {
            const v = setData.values, time = $("#suFromTime");
            const radios = [...document.querySelectorAll('[name="suFrom"]')];
            radios.forEach(r => {
                r.checked = (r.value === "all") === (v.track_from === null);
                r.addEventListener("change", () => { time.disabled = r.value === "all"; });
            });
            time.value = v.track_from || "09:00";
            time.disabled = v.track_from === null || !!setData.locked.track_from;
            $("#suReport").value = v.report_time;
        },
        async save() {
            const all = $('[name="suFrom"][value="all"]').checked;
            await suSave("track_from", all ? null : $("#suFromTime").value);
            await suSave("report_time", $("#suReport").value);
        },
    },
    {
        title: "Project folders",
        body: () => `
            <p>Optional. If you add the folders you keep your work in, the files you
               save there tell the app which project you are working on.</p>
            <div id="suFolders"></div>`,
        ready() {
            renderFolderEditor($("#suFolders"), setData.roots, (edit) => { suSay(""); return saveFolders(edit); });
        },
        async save() {
            const typed = $("#suFolders form input").value.trim();
            if (typed) throw new Error("Press Add to add the folder you typed, or clear the box.");
        },
    },
    {
        title: "AI reports",
        body: () => `
            <p>Your daily report can be written by an AI model running on this PC with
               LM Studio, a free app. Without it, you get a simple report.</p>
            <div class="set-row">
                <label class="set-label" for="suAi">Write reports with AI</label>
                <div class="set-ctl"><input id="suAi" class="set-switch" type="checkbox" role="switch" ${setLock("ai_enabled")}></div>
            </div>
            <div class="set-row" id="suAiFields">
                <label class="set-label" for="suUrl">Server address</label>
                <div class="set-ctl">
                    <input id="suUrl" class="set-input set-wide" type="text" autocomplete="off" spellcheck="false" ${setLock("ai_url")}>
                    <button id="suTest" class="btn" type="button">Test connection</button>
                    ${setLockNote("ai_url")}
                    <div id="suTestMsg" class="set-msg" role="status"></div>
                </div>
            </div>`,
        ready() {
            const v = setData.values, ai = $("#suAi"), fields = $("#suAiFields");
            ai.checked = v.ai_enabled;
            fields.hidden = !v.ai_enabled;
            $("#suUrl").value = v.ai_url;
            const test = () => checkAi($("#suUrl").value, $("#suTest"),
                                       (text, kind) => setMsg("suTestMsg", text, kind));
            ai.addEventListener("change", () => {
                fields.hidden = !ai.checked;
                if (ai.checked) test();
            });
            $("#suTest").addEventListener("click", test);
        },
        async save() {
            const on = $("#suAi").checked;
            if (on) {
                // Ask before saving: with AI already on, a saved address is used at once.
                const { url, remote } = await setRequest("/check-address", { url: $("#suUrl").value });
                if (remote && suWarned !== url) {
                    suWarned = url;
                    throw new Error("Your activity text will be sent to this address. Press Next again if that's what you want.");
                }
                await suSave("ai_url", url);
            }
            await suSave("ai_enabled", on);
        },
    },
    {
        title: "Ready",
        body: () => {
            const from = setData.values.track_from;
            return `
            <p>${suAgain ? "Your changes are saved." : `Tracking runs ${from === null ? "all day" : "from " + suClock(from) + " each day"},
               and your report is written at ${suClock(setData.values.report_time)}${suNow() >= setData.values.report_time ? ", starting tomorrow" : ""}.`}
               You can change all of this later in Settings.</p>
            <div class="set-row">
                <label class="set-label" for="suAuto">Start with Windows</label>
                <div class="set-ctl"><input id="suAuto" class="set-switch" type="checkbox" role="switch"></div>
            </div>`;
        },
        ready() { $("#suAuto").checked = setData.autostart; },
        async save() {
            const want = $("#suAuto").checked;
            if (want === setData.autostart) return;
            setData.autostart = await setAutostart();
            if (setData.autostart !== want) {
                $("#suAuto").checked = setData.autostart;
                throw new Error("Windows did not accept that change. You can continue without it.");
            }
        },
    },
];

// "18:00" as this PC writes times, to match the time fields.
const suClock = (hhmm) => new Date("2000-01-01T" + hhmm)
    .toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

const suNow = () => new Date().toTimeString().slice(0, 5);

const suSave = (key, value) => setData.locked[key] || setData.values[key] === value
    ? null : saveSetting(key, value);

async function suRender() {
    const el = $("#setup");
    try {
        setData = await setRequest("");
    } catch (e) {
        el.innerHTML = `<div class="setup-box"><h2 id="suTitle">Setup</h2><p>${esc(e.message)}</p>
            <div class="setup-actions"><button class="btn primary" id="suRetry" type="button">Try again</button></div></div>`;
        $("#suRetry").addEventListener("click", suRender);
        return;
    }
    if (!suOpen()) return;
    const step = SU_STEPS[suStep], last = suStep === SU_STEPS.length - 1;
    el.innerHTML = `
        <div class="setup-box">
            <div class="setup-head">
                <h2 id="suTitle" tabindex="-1">${step.title}</h2>
                <span class="set-hint">Step ${suStep + 1} of ${SU_STEPS.length}</span>
            </div>
            <div class="setup-body">${step.body()}</div>
            <div id="suMsg" class="set-msg" role="status"></div>
            <div class="setup-actions">
                ${suStep ? `<button class="btn" id="suBack" type="button">Back</button>` : ""}
                <span class="setup-gap"></span>
                ${last && !suAgain ? "" : `<button class="btn ghost" id="suSkip" type="button">${suAgain ? "Close" : "Skip setup"}</button>`}
                <button class="btn primary" id="suNext" type="button">${!last ? "Next" : suAgain ? "Done" : "Start tracking"}</button>
            </div>
        </div>`;
    step.ready();
    if ($("#suBack")) $("#suBack").addEventListener("click", () => { suBusy(true); suStep--; suRender(); });
    if ($("#suSkip")) $("#suSkip").addEventListener("click", () => suAgain ? suClose() : suFinish());
    $("#suNext").addEventListener("click", suNext);
    // Enter in a field goes on, except where a folder path is being added.
    el.querySelectorAll(".setup-body input").forEach(i => {
        if (!i.form) i.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !$("#suNext").disabled) { e.preventDefault(); suNext(); }
        });
    });
    $("#suTitle").focus();
}

const suBusy = (on) => document.querySelectorAll(".setup-actions .btn").forEach(b => { b.disabled = on; });

async function suNext() {
    suBusy(true);
    suSay("");
    try {
        await SU_STEPS[suStep].save();
    } catch (e) {
        suBusy(false);
        suSay(e.message, "err");
        return;
    }
    if (suStep < SU_STEPS.length - 1) { suStep++; suRender(); }
    else if (suAgain) suClose();
    else suFinish();
}

function suClose() {
    closeSetup();
    loadStatus();
    if ($("#tab-settings").classList.contains("active")) loadSettings();
}

async function suFinish() {
    suBusy(true);
    try {
        const r = await fetch("/api/setup/finish", { method: "POST" });
        if (!r.ok) throw new Error();
    } catch {
        suBusy(false);
        suSay("Setup could not be saved. Is the app still running?", "err");
        return;
    }
    const from = setData.values.track_from;
    suClose();
    toast(from !== null && suNow() < from ? `Tracking starts at ${suClock(from)}.` : "Tracking has started.");
}
