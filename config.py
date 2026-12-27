"""Central configuration for the Daily Activity Tracker app."""
import os
from datetime import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
# AI_TODO_DATA_DIR points a second copy (a preview, or the tests) at its own data.
DATA_DIR = Path(os.environ.get("AI_TODO_DATA_DIR", "").strip() or BASE_DIR / "data")
REPORTS_DIR = DATA_DIR / "reports"
DB_PATH = DATA_DIR / "activity.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Project roots
#
# Folders whose SECOND level is a project: <Root>\<Project>\...  The watcher
# only looks inside these, and a file write anywhere under <Project> is
# attributed to that project. Anything not listed here is invisible to it.
#
# The tool is taken from the focused application, never from the folder name:
# the third level is sometimes a tool (Blender, Unreal_Engine) but just as
# often an asset type (FBX, Texture, Render, HDRI, PureRef).
# ---------------------------------------------------------------------------
PROJECT_ROOTS = [
    r"D:\BlenderProjects",
    r"D:\Script",
]

# Never watched, even if someone adds them to PROJECT_ROOTS. These are engine
# installs, marketplace asset libraries, games and the Obsidian vault —
# watching them would log every shader-cache write and invent a project
# called "UE_5.6".
NEVER_WATCH = [
    r"D:\EpicGame",
    r"D:\Games",
    r"D:\GOG",
    r"D:\D5 WorkSpace",
    r"D:\Ideogram",
]

# Extra executables to treat as leisure, beyond the built-in list and the
# game-library detection. Lowercase exe names, e.g. "someindiegame.exe".
# Consulted only for executables that are NOT already in classifier.APP_MAP.
# Changes take effect on the next app start.
EXTRA_LEISURE_EXES = []

# ---------------------------------------------------------------------------
# Browser page classification (see research.classify_page)
#
# All of these are user-editable; lowercase. Rules apply in this order and the
# first match wins: YouTube Studio (host, or "YouTube Studio" as the last
# " - " part of the title) -> channel work; AI_CHAT_HOSTS or an AI chat title
# -> AI assistant; STREAMING_HOSTS or a STREAMING_TITLE_SITES name as the last
# " - " part of the title -> leisure; RESEARCH_STRONG_PHRASES -> research;
# RESEARCH_LEISURE_PHRASES -> leisure; a RESEARCH_TOPICS term on a YouTube
# video or Google search page, or on a docs site -> research. Each host rule
# has a title fallback because rows can have no URL. Changes take effect on
# the next app start.
#   RESEARCH_STRONG_PHRASES   learning words that make a page research even if
#                             it also looks like leisure ("gameplay tutorial").
#   RESEARCH_LEISURE_PHRASES  entertainment words ("gameplay", "trailer").
#   RESEARCH_TOPICS           ordered (display name, [terms]); the first entry
#                             with a matching term names the research topic.
#   RESEARCH_DOCS_HOSTS /     documentation and learning sites (exact host or
#   RESEARCH_DOCS_PREFIXES    subdomain; or any host starting with a prefix).
#   AI_CHAT_HOSTS             AI chat sites, counted as AI Assistant time.
#   AI_CHAT_TITLE_PREFIXES /  for rows with no URL: an AI chat page is one
#   AI_CHAT_TITLE_SITES       whose first " - " part is a PREFIXES name
#                             ("ChatGPT - Logo") or whose last part, or whole
#                             title, is a SITES name ("Some chat - Claude").
#                             Never applied to a YouTube video or a search.
#   STREAMING_HOSTS           video/streaming sites, counted as leisure.
#   STREAMING_TITLE_SITES     streaming site names that appear as the last
#                             " - " part of a page title (for rows with no URL).
RESEARCH_STRONG_PHRASES = [
    "tutorial", "how to", "course", "beginner", "guide", "tips", "tricks",
    "explained", "breakdown", "masterclass", "lesson", "crash course",
    "deep dive", "getting started", "in N minutes",
]
RESEARCH_LEISURE_PHRASES = [
    "gameplay", "game play", "let's play", "playthrough", "full game",
    "boss fight", "live:", "🔴", "trailer", "crate opening",
    "reaction", "highlights", "full tour",
]
RESEARCH_TOPICS = [
    ("Unreal Engine", ["unreal", "ue5", "ue4", "unreal fest", "metahuman",
                       "niagara", "blueprint"]),
    ("Blender", ["blender"]),
    ("Substance", ["substance"]),
    ("ZBrush", ["zbrush"]),
    ("Maya", ["maya"]),
    ("Houdini", ["houdini"]),
    ("AI tools", ["claude", "openai", "chatgpt", "gpt", "llm", "ai agent",
                  "mcp", "dev day", "prompt"]),
    ("Programming", ["python", "kafka", "react", "javascript",
                     "coding agent", "codebase"]),
    ("3D / Real-time", ["shader", "lighting", "rendering", "optimization",
                        "game thread"]),
    ("Obsidian", ["obsidian"]),
]
RESEARCH_DOCS_HOSTS = [
    "dev.epicgames.com", "docs.blender.org", "stackoverflow.com", "arxiv.org",
]
RESEARCH_DOCS_PREFIXES = ("docs.", "learn.", "developer.")
AI_CHAT_HOSTS = [
    "chatgpt.com", "chat.openai.com", "claude.ai", "gemini.google.com",
]
STREAMING_HOSTS = [
    "twitch.tv", "kick.com", "tv.apple.com", "netflix.com", "primevideo.com",
    "hotstar.com", "jiocinema.com", "disneyplus.com", "music.youtube.com",
]
AI_CHAT_TITLE_PREFIXES = ["chatgpt"]
AI_CHAT_TITLE_SITES = ["chatgpt", "claude", "gemini"]
STREAMING_TITLE_SITES = [
    "1shows", "1tube", "twitch", "kick", "watch live on kick", "netflix",
    "prime video", "hotstar", "jiocinema", "disney+", "apple tv",
]

# ---------------------------------------------------------------------------
# Work hours / behaviour
#
# All four values can be overridden with environment variables (handy for
# testing — e.g. set AI_TODO_WORK_START=00:00 to track any time of day, or
# AI_TODO_REPORT_TIME to a minute from now to see the auto-report fire).
# ---------------------------------------------------------------------------
def _env_time(name, default):
    raw = os.environ.get(name, "").strip()
    if raw:
        try:
            h, m = raw.split(":")
            return time(int(h), int(m))
        except ValueError:
            print(f"[config] bad {name}={raw!r}, using default {default}")
    return default


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


# Tracking starts at this time. There is intentionally NO hard end time:
# evening / after-hours work keeps getting logged. The daily report is still
# generated at REPORT_TIME (6:30 PM) but can be regenerated later to include
# after-hours activity.
WORK_START = _env_time("AI_TODO_WORK_START", time(10, 0))    # 10:00 AM
REPORT_TIME = _env_time("AI_TODO_REPORT_TIME", time(18, 30))  # 6:30 PM -> auto report

# How often the tracker samples the foreground window (seconds).
POLL_INTERVAL = _env_int("AI_TODO_POLL_INTERVAL", 5)

# If no keyboard / mouse input for this many seconds, we treat the user as
# idle (lunch / breaks) and do NOT attribute that time to any app.
IDLE_THRESHOLD = _env_int("AI_TODO_IDLE_THRESHOLD", 180)      # 3 minutes

# A single continuous break is only counted up to this cap. Beyond it the user
# is considered "away" (stepped out / left the PC on overnight) and no further
# idle is recorded — this prevents a day from showing many hours of "idle".
IDLE_BREAK_CAP = _env_int("AI_TODO_IDLE_CAP", 1800)          # 30 minutes

# ---------------------------------------------------------------------------
# Tracker robustness
#
# The tracker thread lives for the whole (multi-day) uptime of the process, so
# any call that can block forever will eventually freeze it. These bound the
# damage — see data/tracker.log for what actually happened.
# ---------------------------------------------------------------------------
# Hard deadline for one browser address-bar lookup. UI Automation talks COM to
# the browser process and has no timeout of its own; a busy or remoted browser
# can block the caller indefinitely.
URL_TIMEOUT = _env_int("AI_TODO_URL_TIMEOUT", 3)

# The watchdog complains once the tracker loop has gone this long without
# completing a tick. Must be comfortably above POLL_INTERVAL.
TRACKER_STALL_AFTER = _env_int("AI_TODO_STALL_AFTER", 120)

# How often the tracker writes a "still alive" line to the log.
HEARTBEAT_INTERVAL = _env_int("AI_TODO_HEARTBEAT", 900)      # 15 minutes

# ---------------------------------------------------------------------------
# Dashboard server
# ---------------------------------------------------------------------------
HOST = "127.0.0.1"
PORT = _env_int("AI_TODO_PORT", 8765)
DASHBOARD_URL = f"http://{HOST}:{PORT}"

# ---------------------------------------------------------------------------
# AI summary — local LM Studio (OpenAI-compatible) server
# ---------------------------------------------------------------------------
# LM Studio: Developer tab -> Start Server. Default local address below.
LM_STUDIO_URL = os.environ.get("LM_STUDIO_URL", "http://localhost:1234/v1").rstrip("/")
# Leave blank to auto-detect whichever model is currently loaded in LM Studio.
LM_STUDIO_MODEL = os.environ.get("LM_STUDIO_MODEL", "").strip()
# Used only if auto-detect fails (e.g. server up but nothing loaded yet).
LM_STUDIO_FALLBACK_MODEL = os.environ.get(
    "LM_STUDIO_FALLBACK_MODEL", "google/gemma-4-e4b"
)
# Local generation can be slow; give it room (seconds).
LM_STUDIO_TIMEOUT = int(os.environ.get("LM_STUDIO_TIMEOUT", "180"))

# How many captured notes to keep. A scratchpad, not an archive.
NOTE_KEEP = _env_int("AI_TODO_NOTE_KEEP", 20)

APP_NAME = "Daily Activity Tracker"

# ---------------------------------------------------------------------------
# Research linking (see Tracker._resolve_research)
# ---------------------------------------------------------------------------
# A research session is credited to the project the user was working on when
# they left a folder-verified project no more than this many seconds before it.
RESEARCH_LINK_WINDOW = 900
# A non-research, non-idle session at least this long (seconds) breaks a run of tutorials.
RESEARCH_CHAIN_BREAK = 120

# A file-creating app keeps the project of its last folder-verified write
# across window-title changes (the "carry", see Tracker._resolve_project) only
# while it keeps being used: once this many seconds pass without a session of
# that app that wrote a file or carried the project, the carry expires and the
# app falls back to its window title.
CARRY_EXPIRY = 900
