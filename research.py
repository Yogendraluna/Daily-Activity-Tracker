"""Classify a browser page (title + URL) as research, leisure, YouTube channel
work or AI chat. Pure: no I/O, no clock, never raises. The word lists live in
config.py and are user-editable."""

import re

import config
from browser_url import domain_of
from classifier import _strip_browser_suffix

CATEGORY_FOR_KIND = {
    "research": "Research",
    "leisure": "Leisure",
    "channel": "YouTube Channel",
    "assistant": "AI Assistant",
}

_COUNTER_RE = re.compile(r"^\(\d+\)\s+")
_IN_N_MINUTES_RE = re.compile(r"\bin \d+ minutes?\b")
_PLAIN_TERM_RE = re.compile(r"^[a-z0-9 ]+$")


def _normalise(title):
    t = _strip_browser_suffix((title or "").strip())
    if t.endswith(" - YouTube"):
        t = t[: -len(" - YouTube")]
    t = _COUNTER_RE.sub("", t.strip())
    return t.replace("\u2019", "'").casefold().strip()


def _term_in(term, text):
    term = term.casefold()
    if term == "in n minutes":
        return bool(_IN_N_MINUTES_RE.search(text))
    if _PLAIN_TERM_RE.match(term):
        pattern = r"(?<![a-z0-9])" + re.escape(term) + r"s?(?![a-z0-9])"
        return re.search(pattern, text) is not None
    return term in text


def _any_term(terms, text):
    return any(_term_in(t, text) for t in terms)


def _host_matches(host, hosts):
    return any(host == h or host.endswith("." + h) for h in hosts)


def _last_segment(text):
    return text.rsplit(" - ", 1)[-1].strip()


def _topic_for(text):
    for name, terms in config.RESEARCH_TOPICS:
        if _any_term(terms, text):
            return name
    return None


def classify_page(title, url):
    """Return (kind, topic). kind is "research", "leisure", "channel",
    "assistant" or None; topic is a display name or None."""
    try:
        host = domain_of(url)
        text = _normalise(title)

        if host == "studio.youtube.com":
            return ("channel", None)
        if host and _host_matches(host, config.AI_CHAT_HOSTS):
            return ("assistant", None)
        if host and _host_matches(host, config.STREAMING_HOSTS):
            return ("leisure", None)
        if text and _last_segment(text) in [s.casefold() for s in config.STREAMING_TITLE_SITES]:
            return ("leisure", None)

        if _any_term(config.RESEARCH_STRONG_PHRASES, text):
            return ("research", _topic_for(text) or "General")
        if _any_term(config.RESEARCH_LEISURE_PHRASES, text):
            return ("leisure", None)

        topic = _topic_for(text)
        if topic:
            return ("research", topic)
        if host and (_host_matches(host, config.RESEARCH_DOCS_HOSTS)
                     or host.startswith(tuple(config.RESEARCH_DOCS_PREFIXES))):
            return ("research", "General")
        return (None, None)
    except Exception:
        return (None, None)
