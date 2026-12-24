"""
OgaAI Intent Parser
Supports Nigerian Pidgin, Yoruba, Hausa, Igbo, and code-switched messages.
"""

import re
from dataclasses import dataclass, field
from typing import Optional


class Intent:
    GREETING = "GREETING"
    UNKNOWN  = "UNKNOWN"


@dataclass
class ParseResult:
    intent:     str   = Intent.UNKNOWN
    language:   str   = "en"
    confidence: float = 0.0
    flags:      list  = field(default_factory=list)
    raw:        str   = ""


# ─── Normalisation maps ───────────────────────────────────────────────────────

PIDGIN_MAP = {
    r"\babeg\b":      "",
    r"\boya\b":       "",
    r"\bwetin\b":     "what",
    r"\bdey\b":       "is",
    r"\bnaira\b":     "NGN",
    r"₦":             "NGN ",
}

YORUBA_MAP = {
    r"\bsan owo\b":        "pay",
    r"\bowo\b":            "money",
    r"\bina\b":            "electricity",
    r"\bj[eẹ] k[ií] n\b":  "let me",
    r"\bemi\b":            "i",
}

HAUSA_MAP = {
    r"\bkudin?\b":       "money",
    r"\bduba\b":         "check",
    r"\bsaya\b":         "buy",
    r"\baika(?: da)?\b": "send",
    r"\bbiya\b":         "pay",
    r"\bwuta\b":         "electricity",
    r"\bintanet\b":      "data",
}

IGBO_MAP = {
    r"\bego\b":          "money",
    r"\blelee\b":        "check",
    r"\bz[uụ]ta\b":      "buy",
    r"\bz[iị]p[ua]\b":   "send",
    r"\bzipu\b":         "send",
    r"\bzigara\b":       "send",
    r"\bkw[uụ][oọ]\b":   "pay",
}

GREETING_TRIGGERS = {
    # English / Pidgin
    "how far", "howfar", "hafa", "how body", "wetin dey",
    "sup", "hi", "hello", "hey", "good morning", "good afternoon",
    "good evening", "how now",
    # Yoruba
    "bawo ni", "ẹ kaaro", "ẹ kaasan", "ẹ kaale",
    # Hausa
    "sannu", "ina kwana", "ina wuni", "ya kake", "yaya kake",
    # Igbo
    "ndewo", "kedu", "kedu ka ọ dị",
}


def _normalise(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"(\d+)\s*k\b", lambda m: str(int(m.group(1)) * 1000), t)
    for maps in (YORUBA_MAP, HAUSA_MAP, IGBO_MAP, PIDGIN_MAP):
        for pattern, replacement in maps.items():
            t = re.sub(pattern, replacement, t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()


def _detect_language(raw: str) -> str:
    words = set(raw.lower().split())
    if words & {"owo", "ina", "san", "gba", "emi", "jẹ", "bawo"}:
        return "yo"
    if words & {"kudi", "saya", "duba", "aika", "biya", "sannu", "wuta"}:
        return "ha"
    if words & {"ego", "lelee", "zụta", "zipu", "zigara", "ndewo", "kedu"}:
        return "ig"
    if words & {"abeg", "oya", "wetin", "dey", "shey", "wahala"}:
        return "pcm"
    return "en"


def parse(text: str) -> ParseResult:
    result = ParseResult(raw=text, language=_detect_language(text))
    raw_lower = text.lower().strip()

    if any(t in raw_lower for t in GREETING_TRIGGERS):
        result.intent = Intent.GREETING
        result.confidence = 0.95
        return result

    result.flags = ["needs_llm"]
    return result
