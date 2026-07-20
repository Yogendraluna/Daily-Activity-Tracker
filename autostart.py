"""Register / unregister the app to run at Windows login via the Run key."""
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # non-Windows safety
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DailyActivityTracker"


def _launch_command():
    pyw = Path(sys.executable)
    # Prefer pythonw.exe so no console window pops up at login.
    pyw_no_console = pyw.with_name("pythonw.exe")
    exe = pyw_no_console if pyw_no_console.exists() else pyw
    app = Path(__file__).resolve().parent / "app.py"
    return f'"{exe}" "{app}"'


def is_enabled():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable():
    if winreg is None:
        return False
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
    return True


def disable():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
    return True


def toggle():
    if is_enabled():
        disable()
        return False
    enable()
    return True
