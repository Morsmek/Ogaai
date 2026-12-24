"""
OgaAI Response Engine
Fast path: templated Pidgin replies.
LLM path (priority order): DeepSeek → Anthropic Claude → OpenAI GPT-4o-mini
Set whichever key(s) you have in .env — first available wins.
LLM fine-tune reference: saheedniy02/Llama3-8b-Naija_v1
"""

import os
import httpx
from .intent_parser import ParseResult, Intent
from .actions import ActionResult

GREETING_REPLIES = [
    "How far, Oga! I be OgaAI — your WhatsApp money assistant wey sabi Pidgin. Wetin I fit do for you?\n\n"
    "• *check my balance*\n"
    "• *buy me 500 naira airtime*\n"
    "• *get 1000 naira MTN data*\n"
    "• *send 2k to 08012345678*",
    "E don do, my people! OgaAI dey here. How I fit help you today?",
    "Oya na! Wetin you need? Airtime, data, transfer? I dey for you.",
]

_greeting_idx = 0


def _greeting_reply() -> str:
    global _greeting_idx
    reply = GREETING_REPLIES[_greeting_idx % len(GREETING_REPLIES)]
    _greeting_idx += 1
    return reply


# ─── LLM helpers ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = (
    "You are OgaAI, a friendly Nigerian AI chat assistant. "
    "You understand and reply in Nigerian Pidgin, Yoruba, Hausa, Igbo, and English. "
    "Always match the language the user writes in — if they greet you in Hausa, reply in Hausa; "
    "Igbo in Igbo; Yoruba in Yoruba; Pidgin in Pidgin. "
    "You are warm, funny, and culturally aware of Nigerian life and culture. "
    "Keep replies short and conversational — this is a chat app, not an essay."
)


async def _call_openai_compat(
    url: str, api_key: str, model: str, user_message: str
) -> str:
    """Generic OpenAI-compatible chat completions call (works for DeepSeek, OpenAI, etc.)"""
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}",
                         "Content-Type": "application/json"},
                json={
                    "model": model,
                    "max_tokens": 300,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": user_message},
                    ],
                },
            )
            data = r.json()
            return data["choices"][0]["message"]["content"]
    except Exception:
        return ""


async def _call_claude(user_message: str) -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return ""
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-haiku-4-5-20251001",
                    "max_tokens": 300,
                    "system": SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": user_message}],
                },
            )
            data = r.json()
            return data["content"][0]["text"]
    except Exception:
        return ""


async def _call_pollinations(user_message: str) -> str:
    """
    Pollinations.ai — completely free, no account, no API key.
    https://text.pollinations.ai
    """
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                "https://text.pollinations.ai/",
                json={
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": user_message},
                    ],
                    "model":   "openai",
                    "private": True,
                },
            )
            text = r.text.strip()
            return text if text else ""
    except Exception:
        return ""


async def _llm_reply(user_message: str) -> str:
    """
    LLM fallback chain — zero-cost options first, paid last.

    No key needed:  Pollinations.ai
    Free tier keys: Groq → Gemini → OpenRouter → Cerebras
    Paid keys:      DeepSeek → Anthropic → OpenAI
    """
    # 0. Pollinations — no key, no account, truly free
    reply = await _call_pollinations(user_message)
    if reply:
        return reply

    _oc = _call_openai_compat
    free = [
        ("GROQ_API_KEY",       "https://api.groq.com/openai/v1/chat/completions",                         "llama-3.1-8b-instant"),
        ("GEMINI_API_KEY",     "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-2.0-flash-lite"),
        ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions",                           "meta-llama/llama-3.1-8b-instruct:free"),
        ("CEREBRAS_API_KEY",   "https://api.cerebras.ai/v1/chat/completions",                             "llama3.1-8b"),
    ]
    paid = [
        ("DEEPSEEK_API_KEY", "https://api.deepseek.com/v1/chat/completions", "deepseek-chat"),
        ("OPENAI_API_KEY",   "https://api.openai.com/v1/chat/completions",   "gpt-4o-mini"),
    ]

    for env_var, url, model in free + paid:
        key = os.getenv(env_var)
        if key:
            reply = await _oc(url, key, model, user_message)
            if reply:
                return reply

    reply = await _call_claude(user_message)
    if reply:
        return reply

    return "Hmm, I no fit reply now. Try again in a moment!"


# ─── Public entry point ───────────────────────────────────────────────────────

async def build_reply(
    parsed: ParseResult,
    action_result,
    raw_message: str,
) -> str:
    if parsed.intent == Intent.GREETING:
        return _greeting_reply()
    return await _llm_reply(raw_message)
