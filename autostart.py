"""Register / unregister the app to run at Windows logon.

Uses a Scheduled Task rather than the HKCU Run key. The Run key looks simpler,
but on a machine with Fast Startup enabled (the Windows default) it is silently
unreliable: the logon completes, Explorer starts, and the Run entry is skipped
with no error and nothing in any log. A logon-triggered scheduled task fires
regardless of boot type, survives Task Manager's startup toggles, can wait for
the shell to settle, and can be inspected when it misbehaves.

The Run key is still cleaned up on enable/disable so an older install does not
leave a second launcher behind.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import winreg
except ImportError:                              # non-Windows safety
    winreg = None

TASK_NAME = "DailyActivityTracker"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DailyActivityTracker"

# Give the shell a moment before launching, so the tray icon has somewhere to go.
LOGON_DELAY = "PT20S"

# schtasks would otherwise flash a console window when called from pythonw.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _interpreter():
    """pythonw.exe next to the running interpreter, so no console appears."""
    exe = Path(sys.executable)
    noconsole = exe.with_name("pythonw.exe")
    return noconsole if noconsole.exists() else exe


def _app_path():
    return Path(__file__).resolve().parent / "app.py"


def _run(args):
    """Invoke schtasks quietly. Returns (ok, output)."""
    try:
        p = subprocess.run(["schtasks", *args], capture_output=True, text=True,
                           creationflags=_NO_WINDOW)
        return p.returncode == 0, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return False, str(e)


def _task_xml():
    """Task definition.

    Written as XML rather than assembled on the schtasks command line: the
    launch command contains quoted paths, and /TR quoting is a well-known source
    of tasks that register successfully but never actually run.
    """
    user = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".strip("\\")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Starts the Daily Activity Tracker at logon.</Description>
    <URI>\\{TASK_NAME}</URI>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{user}</UserId>
      <Delay>{LOGON_DELAY}</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{_interpreter()}</Command>
      <Arguments>"{_app_path()}"</Arguments>
      <WorkingDirectory>{_app_path().parent}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


# ---------------------------------------------------------------------------
# Legacy Run-key cleanup
# ---------------------------------------------------------------------------
def _run_key_present():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except OSError:
        return False


def _remove_run_key():
    if winreg is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Public API (unchanged for the tray menu and the dashboard toggle)
# ---------------------------------------------------------------------------
_cache = {"at": 0.0, "value": None}
_CACHE_TTL = 10.0          # /api/status polls this; don't spawn schtasks per call


def is_enabled(refresh=False):
    now = time.time()
    if not refresh and _cache["value"] is not None and now - _cache["at"] < _CACHE_TTL:
        return _cache["value"]
    ok, _ = _run(["/Query", "/TN", TASK_NAME])
    value = ok or _run_key_present()
    _cache.update(at=now, value=value)
    return value


def enable():
    xml = _task_xml()
    # schtasks /XML requires a UTF-16 file with a BOM.
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(path).write_text(xml, encoding="utf-16")
        ok, out = _run(["/Create", "/TN", TASK_NAME, "/XML", path, "/F"])
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass

    if ok:
        _remove_run_key()          # one mechanism only, never two launchers
    else:
        # Fall back so the feature still does *something* if the task service
        # is locked down by policy.
        if winreg is not None:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ,
                                  f'"{_interpreter()}" "{_app_path()}"')
    _cache.update(at=0.0, value=None)
    return True


def disable():
    _run(["/Delete", "/TN", TASK_NAME, "/F"])
    _remove_run_key()
    _cache.update(at=0.0, value=None)
    return True


def toggle():
    if is_enabled(refresh=True):
        disable()
        return False
    enable()
    return True


def status():
    """Diagnostics for 'why didn't it start?'."""
    ok, out = _run(["/Query", "/TN", TASK_NAME, "/V", "/FO", "LIST"])
    return {
        "task_registered": ok,
        "legacy_run_key": _run_key_present(),
        "command": f'"{_interpreter()}" "{_app_path()}"',
        "detail": out.strip() if ok else "",
    }
