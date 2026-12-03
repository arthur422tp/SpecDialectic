"""Translate explicit session control before discovery runs."""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

UserControl = Literal["pause", "stop"]
ControlIntent = Callable[[str], UserControl | None]
ControlKind = Literal["pause", "stop", "budget_stop", "confirm", "resume", "export"]


@dataclass(frozen=True)
class SessionControlEvent:
    kind: ControlKind
    source: Literal["user_message", "command", "experiment"]
    message_id: str | None = None
    reviewed_turn_id: str | None = None
    draft_revision: int | None = None


# Match complete requests, so statements about stopping a product feature stay
# in discovery. The host can supply broader intent recognition separately.
_PAUSE = {
    "pause",
    "please pause",
    "pause here",
    "let's pause here",
    "let's pause for now",
    "暫停",
    "先暫停",
    "暫停一下",
    "先到這裡",
    "暫停探索",
    "先暫停探索",
    "今天先到這裡",
    "先這樣",
    "先停一下",
    "我們先到這裡",
    "暫停一下吧",
    "先暫停一下",
}
_STOP = {
    "stop",
    "please stop",
    "stop asking",
    "stop asking me questions",
    "no more questions",
    "stop the discussion",
    "stop discovery",
    "let's stop here",
    "let's stop for now",
    "stop here",
    "that's enough",
    "停止",
    "停止探索",
    "先停止探索",
    "停止討論",
    "先停止",
    "不用再問",
    "不用再問了",
    "不要再問了",
    "不要再問",
    "別再問了",
    "結束探索",
    "結束討論",
    "先不要再問了",
    "不想繼續探索了",
    "我不想繼續了",
}


def recognize_control(text: str) -> UserControl | None:
    normalized = (
        unicodedata.normalize("NFKC", text).casefold().replace("’", "'").strip()
    )
    clauses = re.split(r"[,!。！、，；;.]+", normalized)
    clauses = [
        clause.strip().removeprefix("請").removeprefix("please ").strip()
        for clause in clauses
        if clause.strip()
    ]
    if not clauses or not all(
        clause in _PAUSE or clause in _STOP for clause in clauses
    ):
        return None
    return "stop" if any(clause in _STOP for clause in clauses) else "pause"
