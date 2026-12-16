"""Normalise any typed phone number (any country, any format) to E.164 so texts reach the guest."""
import re
from typing import Annotated

import phonenumbers
from pydantic import AfterValidator

DEFAULT_REGION = "BS"


def _e164(n) -> str:
    return phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)


def _try(text: str, region):
    try:
        n = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException:
        return None
    return n if phonenumbers.is_valid_number(n) else None


def normalize_phone(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    s = re.split(r"\s*(?:ext\.?|x|#)\s*\d+\s*$", s, flags=re.I)[0]
    d = re.sub(r"\D", "", s)
    if not d:
        return s
    if s.startswith("+"):
        cands = ["+" + re.sub(r"\(0\)", "", s)]
    elif d.startswith("00"):
        cands = ["+" + d[2:]]
    elif d.startswith("011") and len(d) > 11:
        cands = ["+" + d[3:]]
    else:
        cands = []
    for c in cands:
        n = _try(c, None)
        if n:
            return _e164(n)
    if not cands:
        n = _try(s, DEFAULT_REGION) or _try("+" + d, None)
        if n:
            return _e164(n)
    if cands:
        return "+" + re.sub(r"\D", "", cands[0])
    if len(d) == 7:
        return "+1242" + d
    if len(d) == 10:
        return "+1" + d
    return "+" + d


Phone = Annotated[str, AfterValidator(normalize_phone)]
