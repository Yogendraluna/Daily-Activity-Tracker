"""JSON API behind the Settings screen. server.py's guard already limits it to
this PC and to the dashboard's own pages."""
import ipaddress
import threading
from urllib.parse import urlparse

from flask import Blueprint, jsonify, request

import autostart
import llm
import projects
import settings
from applog import get_logger
from settings import SettingError

_log = get_logger("api_settings")
bp = Blueprint("settings_api", __name__, url_prefix="/api/settings")

# Settings with a control on the screen; nothing else can be changed from it.
EDITABLE = ("track_from", "report_time", "idle_minutes", "project_roots",
            "ai_enabled", "ai_url", "ai_model")


def _is_remote(url):
    """True when `url` points at another machine."""
    host = (urlparse(url).hostname or "").lower()
    if host == "localhost":
        return False
    try:
        return not ipaddress.ip_address(host).is_loopback
    except ValueError:
        return True


def _payload():
    return jsonify({
        "values": {k: settings.get(k) for k in EDITABLE},
        "locked": {k: name for k in EDITABLE if (name := settings.env_name(k))},
        "roots": projects.describe_roots(),
        "autostart": autostart.is_enabled(),
        "ai_remote": _is_remote(settings.get("ai_url")),
    })


def _error(message, code=400):
    return jsonify({"error": message}), code


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _check_roots(value):
    """Validate newly added folders. Ones already saved are left alone, so a
    disconnected drive never blocks a change to another folder."""
    known = {projects._norm(r["path"]) for r in settings.get("project_roots")}
    out, seen = [], set()
    for r in settings.clean("project_roots", value):
        if projects._norm(r["path"]) not in known:
            r["path"] = projects.validate_root(r["path"])
        n = projects._norm(r["path"])
        if n in seen:
            raise SettingError("That folder is already in the list.")
        seen.add(n)
        out.append(r)
    return out


@bp.get("")
def read():
    return _payload()


@bp.post("")
def save():
    data = _body()
    if data is None or data.get("key") not in EDITABLE:
        return _error("Unknown setting.")
    key, value = data["key"], data.get("value")
    locked = settings.env_name(key)
    if locked:
        return _error(f"Set by the environment variable {locked}.", 409)
    try:
        settings.set(key, _check_roots(value) if key == "project_roots" else value)
    except SettingError as e:
        return _error(str(e))
    return _payload()


@bp.post("/test-ai")
def test_ai():
    data = _body()
    if data is None:
        return _error("Enter an address.")
    try:
        url = settings.clean("ai_url", data.get("url"))
    except SettingError as e:
        return _error(str(e))
    return jsonify(llm.test_connection(url))


# ---------------------------------------------------------------------------
# The Windows folder window
# ---------------------------------------------------------------------------
_picking = threading.Lock()
_BIF_NEWDIALOGSTYLE = 0x0040        # not in the installed pywin32's shellcon


def _browse():
    """Show the folder window and return the chosen path, or None. Runs on a
    thread of its own because the window needs its own COM apartment."""
    result = {}

    def run():
        import pythoncom
        import win32con
        import win32gui
        from win32com.shell import shell, shellcon

        def opened(hwnd, msg, _lparam, _data):
            # The app is in the background, so the window would open behind
            # the browser. Keep it on top while it is open.
            if msg == shellcon.BFFM_INITIALIZED:
                win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
            return 0

        pythoncom.CoInitialize()
        try:
            pidl, _name, _icon = shell.SHBrowseForFolder(
                0, None, "Choose a project folder",
                shellcon.BIF_RETURNONLYFSDIRS | _BIF_NEWDIALOGSTYLE,
                opened, None)
            if pidl:
                result["path"] = shell.SHGetPathFromIDListW(pidl)
        except Exception as e:
            result["error"] = e
        finally:
            pythoncom.CoUninitialize()

    t = threading.Thread(target=run, daemon=True, name="folder-window")
    t.start()
    t.join()
    if "error" in result:
        raise result["error"]
    return result.get("path")


@bp.post("/pick-folder")
def pick_folder():
    if not _picking.acquire(blocking=False):
        return _error("The folder window is already open.", 409)
    try:
        return jsonify({"path": _browse()})
    except Exception:
        _log.exception("folder window failed")
        return _error("The folder window could not open. Paste the folder path instead.", 500)
    finally:
        _picking.release()
