"""Minimal client for a local LM Studio server (OpenAI-compatible API).

No third-party dependency — uses urllib. Talks to the /v1 endpoints that
LM Studio exposes (Developer tab -> Start Server), defaulting to
http://localhost:1234/v1.
"""
import json
import time as _time
import urllib.error
import urllib.request

from config import (
    LM_STUDIO_FALLBACK_MODEL,
    LM_STUDIO_TIMEOUT,
)
import settings

ENGINE_PREFIX = "lmstudio:"

# Short-lived cache of the /v1/models listing so the dashboard's status polling
# and the scheduler don't ping LM Studio more than a few times a minute. This
# only lists model metadata — it does NOT load a model into memory, so with
# LM Studio's Just-In-Time loading the model stays unloaded until an actual
# report request arrives.
_CACHE_TTL = 15.0
_models_cache = {"ts": 0.0, "ids": None, "url": None}


def _get(path, timeout=4, url=None):
    req = urllib.request.Request((url or settings.get("ai_url")) + path, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _loaded_ids(force=False):
    now = _time.time()
    url = settings.get("ai_url")
    if (not force and _models_cache["url"] == url
            and _models_cache["ids"] is not None
            and now - _models_cache["ts"] < _CACHE_TTL):
        return _models_cache["ids"]
    try:
        data = _get("/models", timeout=3, url=url)
        ids = [m.get("id", "") for m in (data.get("data") or []) if m.get("id")]
    except Exception:
        ids = []
    _models_cache["ids"] = ids
    _models_cache["ts"] = now
    _models_cache["url"] = url
    return ids


def _chat_ids(ids):
    """Drop embedding models — they can't do chat completions."""
    return [i for i in ids if "embed" not in i.lower()]


def is_online():
    """True if LM Studio exposes a usable *chat* model (available to run — with
    JIT loading it may be listed but not yet resident in memory). An embedding
    model alone doesn't count."""
    return bool(_chat_ids(_loaded_ids()))


def test_connection(url=None):
    """Ask the server which models it has, for the Settings screen's Test
    button. Never raises; `message` is written for the user."""
    url = url or settings.get("ai_url")
    try:
        data = _get("/models", timeout=4, url=url)
        models = _chat_ids([m["id"] for m in data["data"] if m.get("id")])
    except (KeyError, TypeError, AttributeError, ValueError):
        return {"ok": False, "models": [],
                "message": f"Something answered at {url}, but it is not an AI server."}
    except Exception:
        return {"ok": False, "models": [],
                "message": f"Nothing answered at {url}. Check that LM Studio is "
                           "open and its server is started."}
    if not models:
        return {"ok": False, "models": [],
                "message": "The server answered, but it has no chat model. "
                           "Download one in LM Studio first."}
    return {"ok": True, "models": models, "message": "Connected."}


def detect_model():
    """Which model to send: the one chosen in Settings, else the available chat model that
    best matches the configured Gemma name, else the first chat model, else the
    fallback name (which JIT loading will pull in on the request)."""
    chosen = settings.get("ai_model")
    if chosen:
        return chosen
    chat = _chat_ids(_loaded_ids())
    if chat:
        fb = LM_STUDIO_FALLBACK_MODEL.lower()
        fb_short = fb.split("/")[-1]
        for i in chat:
            if i.lower() == fb or fb_short in i.lower():
                return i
        return chat[0]
    return LM_STUDIO_FALLBACK_MODEL


def chat(prompt, system=None, temperature=0.4, max_tokens=1500):
    """Send a chat completion. Returns (text, model) on success, else None."""
    model = detect_model()
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }).encode("utf-8")

    req = urllib.request.Request(
        settings.get("ai_url") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=LM_STUDIO_TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
        text = (data["choices"][0]["message"]["content"] or "").strip()
        # Strip any <think>...</think> reasoning blocks some models emit.
        if "</think>" in text:
            text = text.split("</think>")[-1].strip()
        return (text, model) if text else None
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8")[:200]
        except Exception:
            detail = ""
        print(f"[llm] LM Studio HTTP {e.code}: {detail}")
        return None
    except Exception as e:
        print(f"[llm] LM Studio request failed: {e}")
        return None


def is_ai_engine(engine):
    """Was a stored report produced by the local model (vs rule-based)?"""
    return bool(engine) and engine.startswith(ENGINE_PREFIX)
