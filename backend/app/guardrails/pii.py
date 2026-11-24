"""PII redaction for uploaded samples (04_TRD §7b.3).

Redact obvious contact PII (emails, phone numbers) before text is embedded or
sent to the embedding provider. Best-effort for MVP, not a compliance DLP.
"""

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# A phone-like run: optional +, then a run of digits with ()/-/./space separators.
# The digit-count guard in redact_pii rejects short runs (e.g. a salary figure).
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")

EMAIL_TOKEN = "[redacted-email]"
PHONE_TOKEN = "[redacted-phone]"


def redact_pii(text: str | None) -> str:
    if not text:
        return ""
    t = _EMAIL.sub(EMAIL_TOKEN, text)

    def _phone_sub(m: re.Match[str]) -> str:
        digits = sum(c.isdigit() for c in m.group(0))
        return PHONE_TOKEN if digits >= 9 else m.group(0)

    return _PHONE.sub(_phone_sub, t)
