"""Turn a raw (process exe, window title) into a friendly app name, a category
and a best-guess project. The AI summary does the deep 'practice vs project'
reasoning; this just provides clean structured signal."""
import os
import re

# exe (lowercased) -> (Friendly name, category)
APP_MAP = {
    "blender.exe": ("Blender", "3D / Modeling"),
    "unrealeditor.exe": ("Unreal Engine", "Game Dev"),
    "ue4editor.exe": ("Unreal Engine", "Game Dev"),
    "ue5editor.exe": ("Unreal Engine", "Game Dev"),
    "unrealengine.exe": ("Unreal Engine", "Game Dev"),
    "3dsmax.exe": ("3ds Max", "3D / Modeling"),
    "maya.exe": ("Maya", "3D / Modeling"),
    "zbrush.exe": ("ZBrush", "3D / Modeling"),
    "substance painter.exe": ("Substance Painter", "3D / Texturing"),
    "designer.exe": ("Substance Designer", "3D / Texturing"),
    "marmoset toolbag.exe": ("Marmoset Toolbag", "3D / Rendering"),
    "photoshop.exe": ("Photoshop", "2D / Design"),
    "illustrator.exe": ("Illustrator", "2D / Design"),
    "afterfx.exe": ("After Effects", "Video / Motion"),
    "premiere.exe": ("Premiere Pro", "Video / Editing"),
    "adobe premiere pro.exe": ("Premiere Pro", "Video / Editing"),
    "pureref.exe": ("PureRef", "2D / Design"),
    "affinity.exe": ("Affinity", "2D / Design"),
    "realityscan.exe": ("RealityScan", "3D / Photogrammetry"),
    "appletv.exe": ("Apple TV", "Leisure"),
    "vlc.exe": ("VLC", "Leisure"),
    "partyanimals.exe": ("Party Animals", "Leisure"),
    "meldstudio.exe": ("Meld Studio", "Recording"),
    "lockapp.exe": ("Lock screen", "System"),
    "shellexperiencehost.exe": ("Windows Shell", "System"),
    "searchhost.exe": ("Windows Shell", "System"),
    "davinci resolve.exe": ("DaVinci Resolve", "Video / Editing"),
    "resolve.exe": ("DaVinci Resolve", "Video / Editing"),
    "obs64.exe": ("OBS Studio", "Recording"),
    "code.exe": ("VS Code", "Coding"),
    "cursor.exe": ("Cursor", "Coding"),
    "devenv.exe": ("Visual Studio", "Coding"),
    "rider64.exe": ("Rider", "Coding"),
    "pycharm64.exe": ("PyCharm", "Coding"),
    "windowsterminal.exe": ("Terminal", "Coding"),
    "powershell.exe": ("PowerShell", "Coding"),
    "cmd.exe": ("Command Prompt", "Coding"),
    "notepad++.exe": ("Notepad++", "Coding"),
    "chrome.exe": ("Google Chrome", "Browser"),
    "brave.exe": ("Brave", "Browser"),
    "msedge.exe": ("Microsoft Edge", "Browser"),
    "firefox.exe": ("Firefox", "Browser"),
    "opera.exe": ("Opera", "Browser"),
    "claude.exe": ("Claude", "AI Assistant"),
    "chatgpt.exe": ("ChatGPT", "AI Assistant"),
    "discord.exe": ("Discord", "Communication"),
    "slack.exe": ("Slack", "Communication"),
    "whatsapp.exe": ("WhatsApp", "Communication"),
    "telegram.exe": ("Telegram", "Communication"),
    "notion.exe": ("Notion", "Notes"),
    "obsidian.exe": ("Obsidian", "Notes"),
    "explorer.exe": ("File Explorer", "System"),
    "spotify.exe": ("Spotify", "Music"),
    "winword.exe": ("Word", "Documents"),
    "excel.exe": ("Excel", "Documents"),
    "powerpnt.exe": ("PowerPoint", "Documents"),
    "notepad.exe": ("Notepad", "Documents"),
    "cs2.exe": ("Counter-Strike 2", "Leisure"),
    "rustclient.exe": ("Rust", "Leisure"),
    "gta5_enhanced.exe": ("GTA V", "Leisure"),
    "steam.exe": ("Steam", "Leisure"),
    "steamwebhelper.exe": ("Steam", "Leisure"),
    "epicgameslauncher.exe": ("Epic Games Launcher", "Leisure"),
}

# Categories whose applications create files. Only these may be credited with a
# file write (or a carried project); a browser, chat or media app that merely
# had focus while something else wrote a file must not be.
AUTHORING_CATEGORIES = frozenset({
    "Coding", "3D / Modeling", "3D / Texturing", "3D / Photogrammetry",
    "Game Dev", "2D / Design", "Video / Motion", "Video / Editing",
    "Documents", "Notes",
})

# Categories that are never "work done" (background / entertainment / OS noise).
# Leisure still appears in the Today breakdown — the hours are real and hiding
# them would be dishonest — but it is kept out of the AI context, the work-done
# list and anything exported downstream.
NON_WORK_CATEGORIES = {"Music", "System", "Leisure"}


def is_work_category(category):
    return (category or "") not in NON_WORK_CATEGORIES


BROWSER_EXES = {"chrome.exe", "brave.exe", "msedge.exe", "firefox.exe", "opera.exe"}

import settings

# Known games seen on this machine, plus the obvious launchers' own clients.
# The saved `extra_leisure_apps` setting extends it.
LEISURE_EXES = {
    "cs2.exe", "csgo.exe", "rustclient.exe", "gta5_enhanced.exe", "gta5.exe",
    "b1-win64-shipping.exe", "batmanak.exe", "steam.exe", "steamwebhelper.exe",
    "epicgameslauncher.exe", "galaxyclient.exe", "eadesktop.exe",
    "battle.net.exe", "riotclientservices.exe",
}

# Substrings of an executable's full path that mean "installed as a game".
# Each marker names a specific store or launcher directory. A bare "\games\"
# was deliberately left out: a project folder called "Games" is plausible
# authored work, and misclassifying it as Leisure would erase it from the
# report. Matched case-folded against a path whose slashes have been
# normalised. Only consulted for an exe that is NOT in APP_MAP, so a
# Steam-installed Blender stays Blender.
GAME_LIBRARY_MARKERS = (
    os.sep + "steamapps" + os.sep + "common" + os.sep,
    os.sep + "epic games" + os.sep,
    os.sep + "gog galaxy" + os.sep + "games" + os.sep,
    os.sep + "ea games" + os.sep,
    os.sep + "origin games" + os.sep,
    os.sep + "riot games" + os.sep,
    os.sep + "ubisoft" + os.sep,
)

def _in_extra_game_folder(p):
    """True when the normalised path `p` is inside a folder saved as
    `extra_game_folders`. Anchored at the start of the path, never a substring:
    a folder merely named "Games" inside a project must not match."""
    for folder in settings.get("extra_game_folders"):
        f = folder.lower().replace("/", os.sep).rstrip(os.sep)
        if f and p.startswith(f + os.sep):
            return True
    return False


def _is_leisure(exe_l, exe_path):
    """True when this executable is a game rather than a tool."""
    if exe_l in LEISURE_EXES:
        return True
    if exe_l in {e.lower() for e in settings.get("extra_leisure_apps")}:
        return True
    if not exe_path:
        return False
    p = str(exe_path).lower().replace("/", os.sep)
    if _in_extra_game_folder(p):
        return True
    return any(m in p for m in GAME_LIBRARY_MARKERS)

# Suffixes browsers append to their window title -> stripped to get the tab.
BROWSER_SUFFIXES = [
    " - Google Chrome",
    " - Brave",
    " and 1 more page - Brave",
    " - Microsoft​ Edge",
    " - Microsoft Edge",
    " — Mozilla Firefox",
    " - Mozilla Firefox",
    " - Opera",
]

# Known site keywords -> a nicer label for research grouping.
SITE_HINTS = [
    ("youtube", "YouTube"),
    ("- youtube", "YouTube"),
    ("google search", "Google Search"),
    ("stack overflow", "Stack Overflow"),
    ("github", "GitHub"),
    ("artstation", "ArtStation"),
    ("reddit", "Reddit"),
    ("chatgpt", "ChatGPT (web)"),
    ("claude", "Claude (web)"),
    ("gemini", "Gemini"),
    ("documentation", "Docs"),
    ("medium", "Article"),
]


def _strip_browser_suffix(title):
    t = title
    for suf in BROWSER_SUFFIXES:
        if t.endswith(suf):
            return t[: -len(suf)].strip()
    # generic: drop last " - Something Browser" chunk
    return t


def infer_project(exe, title, app_name):
    """Best guess at what the user is working on."""
    if not title:
        return None
    t = title.strip()

    # Blender: "Blender* [C:\\path\\Project.blend]" or "Project.blend - Blender"
    m = re.search(r"([^\\/\[\]]+)\.blend", t, re.IGNORECASE)
    if m:
        return m.group(1).strip()

    # Unreal: "MyGame - Unreal Editor" / "Level - MyGame - Unreal Editor"
    if "unreal" in exe:
        parts = [p.strip() for p in t.split(" - ") if p.strip()]
        parts = [p for p in parts if "unreal" not in p.lower()]
        if parts:
            return parts[-1]

    # Any doc-style app: "File.ext - App" -> File
    fm = re.search(r"([^\\/]+\.(?:psd|ai|aep|prproj|max|ma|mb|ztl|spp|sbs|uproject|py|cpp|cs|js|ts|tsx|blend1?))",
                   t, re.IGNORECASE)
    if fm:
        return os.path.splitext(fm.group(1))[0].strip()

    # Browser: classify site
    if exe in BROWSER_EXES:
        low = t.lower()
        for key, label in SITE_HINTS:
            if key in low:
                return label
        tab = _strip_browser_suffix(t)
        return (tab[:40] + "…") if len(tab) > 40 else tab or "Web"

    # Generic "Something - App": take the leading segment as the doc/project.
    if " - " in t:
        lead = t.split(" - ")[0].strip()
        if lead and lead.lower() != app_name.lower():
            return lead[:50]
    return None


def classify(exe, title, url=None, exe_path=None):
    """Return (app_name, category, project).

    `exe_path` is the executable's full path when known. It is only consulted
    for an exe that is NOT in APP_MAP, so a game-library install of a real tool
    is still classified as that tool.
    """
    exe_l = (exe or "").lower()
    app_name, category = APP_MAP.get(exe_l, (None, None))
    if app_name is None:
        # Unknown app: derive a name from the exe.
        base = os.path.splitext(exe_l)[0] if exe_l else "Unknown"
        app_name = base.replace("_", " ").title() if base else "Unknown"
        category = "Leisure" if _is_leisure(exe_l, exe_path) else "Other"
    if exe_l in BROWSER_EXES and url:
        import browser_url
        site = browser_url.site_name(url)
        if site:
            return app_name, category, site
    project = infer_project(exe_l, title or "", app_name)
    return app_name, category, project
