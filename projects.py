"""Map a file path to the project it belongs to.

The convention on disk is <Root>\\<Project>\\<anything>, so the project is the
first path segment beneath a declared root. Pure functions only — no Windows
API and no filesystem access except the existence check in active_roots().
"""
import os
from typing import NamedTuple

from config import NEVER_WATCH, PROJECT_ROOTS


class ProjectRef(NamedTuple):
    project: str
    root: str


def _norm(p):
    """Comparable form of a path: absolute, normalised separators, case-folded.

    normcase() lowercases on Windows and leaves length unchanged, so an offset
    into the normalised string is also a valid offset into the original — which
    is how resolve() recovers the project's real casing.
    """
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def active_roots(roots=None):
    """Declared roots that are usable: not in NEVER_WATCH, and present on disk.

    A root on a disconnected drive is skipped rather than fatal — the tracker
    has to keep running without it.
    """
    roots = PROJECT_ROOTS if roots is None else roots
    banned = {_norm(b) for b in NEVER_WATCH}
    out = []
    for r in roots:
        n = _norm(r)
        if n in banned or any(n.startswith(b + os.sep) for b in banned):
            continue
        if not os.path.isdir(r):
            continue
        out.append(r)
    return out


def resolve(path, roots=None):
    """ProjectRef for a path under a declared root, else None.

    Returns None when the path IS a root, when it sits directly inside one
    (no project folder above it), or when no root matches.
    """
    if not path:
        return None
    # A relative path would be anchored to the tracker's own working directory
    # by abspath() below and silently attributed to whatever project that
    # happens to be. Only drive-qualified absolute paths ("D:\...") are accepted;
    # relative ("x.py"), drive-relative ("D:x.py") and rooted-without-drive
    # ("\x") forms are all rejected.
    if not (os.path.splitdrive(path)[0] and os.path.isabs(path)):
        return None
    roots = PROJECT_ROOTS if roots is None else roots
    target = _norm(path)
    original = os.path.normpath(os.path.abspath(path))

    best = None                       # (normalised root, declared root)
    for r in roots:
        n = _norm(r)
        # The separator matters: D:\Scripts must not match the root D:\Script.
        if not target.startswith(n + os.sep):
            continue
        if best is None or len(n) > len(best[0]):
            best = (n, r)
    if best is None:
        return None

    rel = original[len(best[0]) + 1:]
    parts = [p for p in rel.split(os.sep) if p]
    if len(parts) < 2:
        # A file lying loose in the root has no project folder above it.
        return None
    return ProjectRef(project=parts[0], root=best[1])
