"""Watch declared project roots for file writes, so the tracker can learn the
real path of what is being worked on instead of guessing from a window title.

Only the filter lives here for now; the watching thread is added alongside it.
"""
import os

# Whole path segments that mean "generated, not authored". Matched case-folded
# against each segment, never as a substring: a project called "Saved Game" is
# authored work and must survive.
IGNORED_SEGMENTS = {
    ".git", ".hg", ".svn", ".vs", ".idea", ".gradle",
    "__pycache__", "node_modules", "venv", ".venv", "env",
    "saved", "intermediate", "deriveddatacache", "binaries", "build", "obj",
    "bin", "dist", ".next", ".cache", "logs",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".superpowers",
    "site-packages", ".expo",
}

# Extensions that are never the thing you were working on.
IGNORED_SUFFIXES = (
    ".tmp", ".temp", ".lock", ".bak", ".log", ".pyc", ".pyo",
    ".blend1", ".blend2", ".blend3", ".autosave", ".asv",
    ".crdownload", ".part", ".partial", ".swp", ".swo", ".ldb", ".db-journal",
    # The tracker's own database lives inside a watched root (config.DATA_DIR
    # under D:\Script), so its continuous writes must never count as work.
    ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3",
)

# Filename prefixes used by editors and Office for lock / scratch files.
IGNORED_PREFIXES = ("~$", "~", ".#", ".~lock.")


def is_interesting(path):
    """True if this write plausibly represents work the user did."""
    if not path:
        return False
    norm = str(path).replace("/", os.sep)
    name = os.path.basename(norm)
    if not name:
        return False

    low = name.lower()
    if low.endswith(IGNORED_SUFFIXES):
        return False
    if any(name.startswith(p) for p in IGNORED_PREFIXES):
        return False

    head = os.path.dirname(norm)
    for seg in head.split(os.sep):
        if seg.lower() in IGNORED_SEGMENTS:
            return False
    return True
