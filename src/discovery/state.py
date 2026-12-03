"""Temporary data contracts for the M1.1 graph topology."""

from dataclasses import dataclass
from typing import Literal, TypedDict

Status = Literal["exploring", "awaiting_confirmation", "paused", "completed"]
Verdict = Literal["continue", "converged", "blocked", "inconclusive"]
TurnCommand = Literal["message", "pause", "stop", "budget_stop"]


@dataclass(frozen=True)
class Message:
    id: str
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class Action:
    reply: str
    question: str | None = None


@dataclass(frozen=True)
class Proposal:
    patch: object
    action: Action


@dataclass(frozen=True)
class Preview:
    """Validated draft and rejected operations returned by the injected validator."""

    items: tuple[str, ...]
    rejected_operations: tuple[str, ...] = ()


@dataclass(frozen=True)
class Review:
    verdict: Verdict
    summary: str


@dataclass(frozen=True)
class Recommendation:
    turn_id: str
    revision: int


@dataclass(frozen=True)
class Snapshot:
    items: tuple[str, ...] = ()
    revision: int = 0
    messages: tuple[Message, ...] = ()
    questions: tuple[str, ...] = ()
    status: Status = "exploring"
    recommendation: Recommendation | None = None


@dataclass(frozen=True)
class TurnOutcome:
    snapshot: Snapshot
    response: str
    review: Review | None
    rejected_operations: tuple[str, ...]
    error: str | None


@dataclass(frozen=True)
class Session:
    snapshot: Snapshot = Snapshot()
    latest_outcome: TurnOutcome | None = None


class DiscoveryGraphState(TypedDict, total=False):
    session_id: str
    turn_id: str
    command: TurnCommand
    user_message: Message | None
    base: Snapshot
    previous_outcome: TurnOutcome | None
    raw_patch: object
    preview: Preview
    review: Review
    action: Action
    error: str
    committed_outcome: TurnOutcome
    response: str
