"""Input sanitization for untrusted text (04_TRD §7b.2).

Strip HTML/script, remove control characters, normalize whitespace and cap
length before the text is stored or placed in a prompt.
"""

import re

_SCRIPT = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INLINE_WS = re.compile(r"[ \t\x0b\f\r]+")
_BLANK_LINES = re.compile(r"\n{3,}")

DEFAULT_MAX_LEN = 12_000


def sanitize(text: str | None, max_len: int = DEFAULT_MAX_LEN) -> str:
    if not text:
        return ""
    t = _SCRIPT.sub(" ", text)
    t = _TAG.sub(" ", t)
    t = _CONTROL.sub("", t)
    t = _INLINE_WS.sub(" ", t)
    t = _BLANK_LINES.sub("\n\n", t)
    t = t.strip()
    if len(t) > max_len:
        t = t[:max_len].rstrip() + "…"
    return t
