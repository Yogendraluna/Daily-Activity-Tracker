"""Google Calendar plugin — read-only 'Sign in with Google' integration.

Consumer-grade flow: the developer ships a `client_secret.json` (a Google Cloud
"Desktop app" OAuth client) in the data/ folder ONCE. Each user then just clicks
Connect -> Google's consent screen opens in their browser -> approved. The
refresh token is cached locally so they never sign in again.

Everything is best-effort: if the libraries or credentials are missing, the
plugin reports a clear state instead of erroring.
"""
from datetime import datetime, timedelta, timezone

from config import DATA_DIR

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
CLIENT_SECRET = DATA_DIR / "client_secret.json"
TOKEN_FILE = DATA_DIR / "gcal_token.json"


def _libs():
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        return Credentials, InstalledAppFlow, Request, build
    except Exception:
        return None


def status():
    return {
        "libs": _libs() is not None,
        "configured": CLIENT_SECRET.exists(),
        "connected": TOKEN_FILE.exists(),
    }


def _creds():
    libs = _libs()
    if not libs or not TOKEN_FILE.exists():
        return None
    Credentials, _flow, Request, _build = libs
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    except Exception:
        return None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            return None
    return creds if (creds and creds.valid) else None


def connect():
    """Run the OAuth consent flow (opens the user's browser). Blocking."""
    libs = _libs()
    if not libs:
        return {"ok": False, "error": "Google libraries are not installed."}
    if not CLIENT_SECRET.exists():
        return {"ok": False, "error": "client_secret.json not found in the data/ folder."}
    _cred, InstalledAppFlow, _req, _build = libs
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent",
                                      authorization_prompt_message="")
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def disconnect():
    try:
        if TOKEN_FILE.exists():
            TOKEN_FILE.unlink()
    except Exception:
        pass
    return {"ok": True}


def upcoming(max_results=12):
    libs = _libs()
    creds = _creds()
    if not (libs and creds):
        return []
    _cred, _flow, _req, build = libs
    try:
        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
        now = datetime.now(timezone.utc).isoformat()
        res = service.events().list(
            calendarId="primary", timeMin=now, maxResults=max_results,
            singleEvents=True, orderBy="startTime",
        ).execute()
        out = []
        for e in res.get("items", []):
            start = e.get("start", {})
            end = e.get("end", {})
            out.append({
                "title": e.get("summary", "(no title)"),
                "start": start.get("dateTime", start.get("date")),
                "end": end.get("dateTime", end.get("date")),
                "all_day": "date" in start,
                "location": e.get("location"),
                "link": e.get("hangoutLink") or e.get("htmlLink"),
            })
        return out
    except Exception as e:
        print(f"[gcal] fetch failed: {e}")
        return []


def events(back_days=30, fwd_days=45, max_results=250):
    """Richer event window (past + future) for the Meetings page — includes
    attendees and Meet links."""
    libs = _libs()
    creds = _creds()
    if not (libs and creds):
        return []
    _cred, _flow, _req, build = libs
    try:
        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
        now = datetime.now(timezone.utc)
        res = service.events().list(
            calendarId="primary",
            timeMin=(now - timedelta(days=back_days)).isoformat(),
            timeMax=(now + timedelta(days=fwd_days)).isoformat(),
            maxResults=max_results, singleEvents=True, orderBy="startTime",
        ).execute()
        out = []
        for e in res.get("items", []):
            start, end = e.get("start", {}), e.get("end", {})
            atts = []
            for a in (e.get("attendees") or [])[:12]:
                nm = a.get("displayName") or (a.get("email", "").split("@")[0]) or "?"
                atts.append({"name": nm, "initial": nm[:1].upper()})
            out.append({
                "title": e.get("summary", "(no title)"),
                "start": start.get("dateTime", start.get("date")),
                "end": end.get("dateTime", end.get("date")),
                "all_day": "date" in start,
                "location": e.get("location"),
                "link": e.get("hangoutLink") or e.get("htmlLink"),
                "meet": bool(e.get("hangoutLink")),
                "attendees": atts,
            })
        return out
    except Exception as e:
        print(f"[gcal] events fetch failed: {e}")
        return []
