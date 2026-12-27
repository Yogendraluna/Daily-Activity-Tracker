"""Map a file path to the project it belongs to.

The user lists their project folders in Settings. Each is one of two kinds:
"children" (every folder directly inside it is a project) or "single" (the
folder itself is one project). resolve() is pure path arithmetic; the other
functions look at the disk.
"""
import os
from typing import NamedTuple

import settings
from settings import SettingError

# How many project names to show beside a folder.
MAX_NAMES = 12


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


def _is_under(path, base):
    """True if normalised `path` is `base` or lies beneath it."""
    return path == base or path.startswith(base.rstrip(os.sep) + os.sep)


def _path_and_kind(root):
    """A saved root is {"path", "kind"}; a plain string means "children"."""
    if isinstance(root, str):
        return root, "children"
    return root["path"], root["kind"]


def active_roots(roots=None):
    """Paths of the project folders that can be watched now.

    A folder on a disconnected drive is skipped rather than fatal — the tracker
    has to keep running without it. It stays saved, and
    watcher.check() picks it up once the drive is back.
    """
    roots = settings.get("project_roots") if roots is None else roots
    ignored = [_norm(f) for f in settings.get("ignored_folders")]
    out = []
    for r in roots:
        path, _kind = _path_and_kind(r)
        n = _norm(path)
        if any(_is_under(n, b) for b in ignored) or not os.path.isdir(path):
            continue
        out.append(path)
    return out


def validate_root(path):
    """The cleaned path of a folder the user wants to add, or SettingError.

    Applied when a folder is added, never when saved ones are loaded, so an
    unplugged drive cannot make a saved folder disappear.
    """
    path = (path or "").strip().strip('"')
    if not (os.path.splitdrive(path)[0] and os.path.isabs(path)):
        raise SettingError("Enter the full folder path, such as D:\\Projects.")
    path = os.path.normpath(path)
    n = _norm(path)
    if os.path.dirname(n) == n:
        raise SettingError("Choose a folder, not a whole drive.")
    home = os.environ.get("USERPROFILE")
    system = [os.environ.get(name) for name in (
        "WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
        "ProgramData", "APPDATA", "LOCALAPPDATA")]
    if home:
        system.append(os.path.join(home, "AppData"))
    for base in system:
        if base and _is_under(n, _norm(base)):
            raise SettingError("That folder belongs to Windows or installed apps. "
                               "Choose one that holds your own work.")
    if home and _is_under(_norm(home), n):
        raise SettingError("That folder holds your whole user account. "
                           "Choose a folder inside it.")
    if not os.path.isdir(path):
        raise SettingError("That folder could not be found.")
    return path


def _project_names(path, kind):
    if kind == "single":
        return [os.path.basename(path.rstrip("\\/"))]
    from watcher import IGNORED_SEGMENTS
    try:
        with os.scandir(path) as entries:
            names = [e.name for e in entries if e.is_dir()
                     and not e.name.startswith((".", "$"))
                     and e.name.lower() not in IGNORED_SEGMENTS]
    except OSError:
        return []
    return sorted(names, key=str.lower)[:MAX_NAMES]


def describe_roots():
    """The saved folders as the Settings screen shows them."""
    out = []
    for r in settings.get("project_roots"):
        missing = not os.path.isdir(r["path"])
        out.append({**r, "missing": missing,
                    "projects": [] if missing else _project_names(r["path"], r["kind"])})
    return out


def resolve(path, roots=None):
    """ProjectRef for a path inside a project folder, else None.

    Returns None when the path IS a root, when it sits directly inside a
    "children" root (no project folder above it), or when no root matches.
    The longest matching root wins.
    """
    if not path:
        return None
    # A relative path would be anchored to the tracker's own working directory
    # by abspath() below and silently attributed to whatever project that
    # happens to be. Only drive-qualified absolute paths ("D:\...") are accepted;
    # relative ("x.py"), drive-relative ("D:x.py") and rooted-without-drive
    # ("\\x") forms are all rejected.
    if not (os.path.splitdrive(path)[0] and os.path.isabs(path)):
        return None
    roots = settings.get("project_roots") if roots is None else roots
    target = _norm(path)
    original = os.path.normpath(os.path.abspath(path))

    best = None                       # (normalised root, declared path, kind)
    for r in roots:
        declared, kind = _path_and_kind(r)
        n = _norm(declared)
        # The separator matters: D:\Works must not match the root D:\Work.
        if not target.startswith(n + os.sep):
            continue
        if best is None or len(n) > len(best[0]):
            best = (n, declared, kind)
    if best is None:
        return None

    n, declared, kind = best
    if kind == "single":
        return ProjectRef(os.path.basename(os.path.normpath(declared)), declared)
    parts = [p for p in original[len(n) + 1:].split(os.sep) if p]
    if len(parts) < 2:
        # A file lying loose in the root has no project folder above it.
        return None
    return ProjectRef(project=parts[0], root=declared)
