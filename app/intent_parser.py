"""
OgaAI Intent Parser
Inspired by LPMatrix/owo — Nigerian NLU intent parser.
Supports Nigerian Pidgin, Yoruba, Hausa, Igbo, and code-switched commands.
"""

import re
from dataclasses import dataclass, field
from typing import Optional


# ─── Intent constants ────────────────────────────────────────────────────────

class Intent:
    CHECK_BALANCE = "CHECK_BALANCE"
    BUY_AIRTIME   = "BUY_AIRTIME"
    BUY_DATA      = "BUY_DATA"
    SEND_MONEY    = "SEND_MONEY"
    PAY_BILL      = "PAY_BILL"
    GREETING      = "GREETING"
    UNKNOWN       = "UNKNOWN"


# ─── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class ParseResult:
    intent: str = Intent.UNKNOWN
    amount: Optional[float] = None
    currency: str = "NGN"
    recipient: Optional[str] = None
    bank: Optional[str] = None
    network: Optional[str] = None
    phone: Optional[str] = None
    language: str = "en-pidgin"
    confidence: float = 0.0
    flags: list = field(default_factory=list)
    raw: str = ""


# ─── Pidgin / multilingual normalisation ─────────────────────────────────────

PIDGIN_MAP = {
    r"\babeg\b":        "",          # polite prefix — strip
    r"\bpls\b":         "",
    r"\bplease\b":      "",
    r"\boya\b":         "",          # filler — strip
    r"\be don do\b":    "",
    r"\bwetin\b":       "what",
    r"\bdey\b":         "is",
    r"\bmy guy\b":      "my friend",
    r"\bmy people\b":   "my friend",
    r"\bbrother\b":     "my friend",
    r"\bsister\b":      "my friend",
    r"\bnaira\b":       "NGN",
    r"₦":               "NGN ",
    r"\bk\b":           "000",       # 2k → 2000 (handled separately)
}

# Yoruba keywords → English concept
YORUBA_MAP = {
    r"\bsan owo\b":     "pay",
    r"\bowo\b":         "money",
    r"\bina\b":         "electricity",
    r"\bomi\b":         "water",
    r"\bgba\b":         "collect",
    r"\ble\b":          "",
    r"\bpe\b":          "call",
    r"\bj[eẹ] k[ií] n\b": "let me",
    r"\bemi\b":         "i",
    r"\bmi\b":          "me",
}

# Hausa keywords → English concept (keep greeting words — matched on raw text before stripping)
HAUSA_MAP = {
    r"\bkudin?\b":          "money",   # kudi / kudin (genitive)
    r"\basusun?\b":         "account",
    r"\bduba\b":            "check",
    r"\bsaya\b":            "buy",
    r"\baika(?: da)?\b":    "send",
    r"\bcanja\b":           "transfer",
    r"\bbiya\b":            "pay",
    r"\blissafi\b":         "bill",
    r"\bwuta\b":            "electricity",
    r"\bintanet\b":         "data",
    r"\blokaci\b":          "airtime",
}

# Igbo keywords → English concept
IGBO_MAP = {
    r"\bego\b":                     "money",
    r"\basụsụ\b":                   "account",
    r"\blelee\b":                   "check",
    r"\bz[uụ]ta\b":                 "buy",
    r"\bz[iị]p[ua]\b":              "send",   # zipu / zịpu / zịpa
    r"\bzipu\b":                    "send",   # plain-ascii variant
    r"\bzigara\b":                  "send",
    r"\bkw[uụ][oọ]\b":              "pay",
    r"\b[uụ]gw[oọ]\b":              "bill",
    r"\b[oọ]k[uụ]\b":               "electricity",
    r"\bintanet\b":                 "data",
}

NETWORK_ALIASES = {
    "mtn":      "MTN",
    "airtel":   "AIR",
    "air":      "AIR",
    "glo":      "GLO",
    "9mobile":  "ETI",
    "etisalat": "ETI",
    "9mob":     "ETI",
}

GREETING_TRIGGERS = {
    # English / Pidgin
    "how far", "howfar", "hafa", "how body", "wetin dey",
    "sup", "hi", "hello", "hey", "good morning", "good afternoon",
    "good evening", "oga", "how now",
    # Yoruba
    "bawo ni", "ẹ kaaro", "ẹ kaasan", "ẹ kaale",
    # Hausa
    "sannu", "ina kwana", "ina wuni", "ya kake", "yaya kake",
    # Igbo
    "ndewo", "kedu", "kedu ka ọ dị",
}

BALANCE_TRIGGERS = [
    # English / Pidgin
    r"check.{0,20}balance", r"balance.{0,20}check",
    r"how much.{0,20}(i|my).{0,10}(get|have|dey)",
    r"(i|my).{0,10}(balance|account)",
    r"wetin.{0,20}dey.{0,20}account",
    # After normalisation Hausa "duba kudi/asusun" → "check money/account"
    # and Igbo "lelee ego" → "check money" — these catch both:
    r"check.{0,20}(money|account)",
    # Hausa raw: "nawa kudin na" (how much money I have)
    r"nawa.{0,15}kudin?",
    # Igbo raw: "ego ole m nwere"
    r"ego.{0,10}ole",
]

AIRTIME_TRIGGERS = [
    # English / Pidgin
    r"(buy|get|send|recharge).{0,20}airtime",
    r"airtime.{0,20}(for|of|worth)",
    r"top.{0,5}up", r"load.{0,5}airtime",
    r"(buy|get).{0,10}credit",
    # Hausa: "saya airtime" / "saya lokaci"
    r"saya.{0,15}(airtime|lokaci)",
    # Igbo: "zụta airtime"
    r"z[ụu]ta.{0,15}airtime",
]

DATA_TRIGGERS = [
    # English / Pidgin
    r"(buy|get|subscribe|sub).{0,20}data",
    r"data.{0,20}(bundle|plan|sub)",
    r"(get|buy).{0,20}(mb|gb).{0,20}data",
    r"internet.{0,20}(data|plan|bundle)",
    # Hausa: "saya data" / "saya intanet"
    r"saya.{0,15}(data|intanet)",
    # Igbo: "zụta data" / "data internet"
    r"z[ụu]ta.{0,15}(data|intanet)",
]

SEND_TRIGGERS = [
    # English / Pidgin
    r"(send|transfer|move).{0,20}(money|naira|NGN|cash|funds)",
    r"send\s+\d", r"transfer\s+\d",
    r"(give|pay).{0,20}(my|a)\s+(guy|friend|brother|sister)",
    r"(credit|fund).{0,20}(account|wallet)",
    # Hausa: "aika da kudi" / "canja kudi"
    r"(aika|canja).{0,15}kudi",
    # Igbo: "zipu ego" / "zigara ego"
    r"(zipu|zigara).{0,15}ego",
]

BILL_TRIGGERS = [
    # English / Pidgin
    r"(pay|settle).{0,20}(bill|light|electricity|water|dstv|gotv|startime)",
    r"san owo",
    r"recharge.{0,20}(prepaid|meter|nepa|phcn)",
    r"buy.{0,20}(unit|token).{0,20}(light|electricity|nepa|phcn)",
    # Hausa: "biya kudin wuta" / "biya lissafi"
    r"biya.{0,20}(wuta|lissafi|kudi)",
    # Igbo: "kwụọ ụgwọ" / "kwụọ ụgwọ ọkụ"
    r"kw[ụu][oọ].{0,15}([ụu]gw[oọ]|[oọ]k[ụu])",
]


def _normalise(text: str) -> str:
    """Apply Pidgin, Yoruba, Hausa, and Igbo normalisations."""
    t = text.lower().strip()

    # "2k" → "2000"
    t = re.sub(r"(\d+)\s*k\b", lambda m: str(int(m.group(1)) * 1000), t)

    for maps in (YORUBA_MAP, HAUSA_MAP, IGBO_MAP, PIDGIN_MAP):
        for pattern, replacement in maps.items():
            t = re.sub(pattern, replacement, t, flags=re.IGNORECASE)

    return re.sub(r"\s+", " ", t).strip()


def _extract_amount(text: str) -> Optional[float]:
    """Extract the first numeric amount from text (handles commas)."""
    m = re.search(r"[\d,]+(?:\.\d+)?", text)
    if m:
        try:
            return float(m.group().replace(",", ""))
        except ValueError:
            pass
    return None


def _extract_phone(text: str) -> Optional[str]:
    """Extract Nigerian phone number if present."""
    m = re.search(r"(?:0|\+?234)([789]\d{9})", text.replace(" ", ""))
    if m:
        digits = m.group(1)
        return f"0{digits}"
    return None


def _extract_network(text: str) -> Optional[str]:
    for alias, code in NETWORK_ALIASES.items():
        if re.search(rf"\b{alias}\b", text, re.IGNORECASE):
            return code
    return None


def _detect_language(raw: str) -> str:
    words = set(raw.lower().split())
    if words & {"owo", "ina", "san", "gba", "emi", "jẹ", "kí", "bawo"}:
        return "yo"   # Yoruba
    if words & {"kudi", "saya", "duba", "aika", "biya", "sannu", "lissafi", "wuta"}:
        return "ha"   # Hausa
    if words & {"ego", "lelee", "zụta", "zipu", "zigara", "kwụọ", "ndewo", "kedu"}:
        return "ig"   # Igbo
    if words & {"abeg", "oya", "wetin", "dey", "na", "shey", "wahala"}:
        return "pcm"  # Nigerian Pidgin
    return "en"


def _match_any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


# ─── Public API ───────────────────────────────────────────────────────────────

def parse(text: str) -> ParseResult:
    """
    Parse a user message into a structured ParseResult.
    Mirrors the OWO result structure: intent + entities + flags.
    """
    result = ParseResult(raw=text, language=_detect_language(text))
    normalised = _normalise(text)
    raw_lower = text.lower().strip()
    flags: list[str] = []

    # ── GREETING — check raw text so greeting words aren't stripped first ─────
    if any(t in raw_lower for t in GREETING_TRIGGERS):
        result.intent = Intent.GREETING
        result.confidence = 0.95
        return result

    # ── CHECK_BALANCE ─────────────────────────────────────────────────────────
    if _match_any(BALANCE_TRIGGERS, normalised):
        result.intent = Intent.CHECK_BALANCE
        result.confidence = 0.90
        return result

    # ── BUY_DATA (before airtime to avoid false match) ────────────────────────
    if _match_any(DATA_TRIGGERS, normalised):
        result.intent = Intent.BUY_DATA
        result.amount = _extract_amount(normalised)
        result.network = _extract_network(normalised) or _extract_network(text)
        result.phone = _extract_phone(text)
        if result.amount is None:
            flags.append("missing_amount")
        if result.network is None:
            flags.append("missing_network")
        result.confidence = 0.85 if not flags else 0.60
        result.flags = flags
        return result

    # ── BUY_AIRTIME ───────────────────────────────────────────────────────────
    if _match_any(AIRTIME_TRIGGERS, normalised):
        result.intent = Intent.BUY_AIRTIME
        result.amount = _extract_amount(normalised)
        result.network = _extract_network(normalised) or _extract_network(text)
        result.phone = _extract_phone(text)
        if result.amount is None:
            flags.append("missing_amount")
        result.confidence = 0.85 if not flags else 0.60
        result.flags = flags
        return result

    # ── SEND_MONEY ────────────────────────────────────────────────────────────
    if _match_any(SEND_TRIGGERS, normalised):
        result.intent = Intent.SEND_MONEY
        result.amount = _extract_amount(normalised)
        result.phone = _extract_phone(text)
        if result.amount is None:
            flags.append("missing_amount")
        if result.phone is None:
            flags.append("missing_recipient_phone")
        result.confidence = 0.80 if not flags else 0.55
        result.flags = flags
        return result

    # ── PAY_BILL ──────────────────────────────────────────────────────────────
    if _match_any(BILL_TRIGGERS, normalised):
        result.intent = Intent.PAY_BILL
        result.amount = _extract_amount(normalised)
        if result.amount is None:
            flags.append("missing_amount")
        result.confidence = 0.80 if not flags else 0.55
        result.flags = flags
        return result

    # ── UNKNOWN ───────────────────────────────────────────────────────────────
    flags.append("needs_llm_provider")
    result.flags = flags
    result.confidence = 0.0
    return result
