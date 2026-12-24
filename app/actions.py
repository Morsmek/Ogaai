"""
OgaAI Actions — placeholder module.
Financial actions (airtime, data, transfers, bills) are not implemented.
All intents beyond GREETING are handled directly by the response engine LLM.
"""

from dataclasses import dataclass
from .intent_parser import ParseResult


@dataclass
class ActionResult:
    success: bool
    message: str
    data: dict | None = None


async def dispatch(parsed: ParseResult, user_id: str) -> ActionResult:
    return ActionResult(success=False, message="")
