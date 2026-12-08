"""State contracts for single-turn discovery."""

from dataclasses import dataclass, field
from typing import Annotated, Literal, TypedDict
from uuid import uuid4

from .control import SessionControlEvent
from .domain import AppliedOperation, RejectedOperation, RequirementItem
from .public_lookup import PublicSource

Status = Literal["exploring", "awaiting_confirmation", "paused", "completed"]
Verdict = Literal["continue", "converged", "blocked", "inconclusive"]
ModelStage = Literal["chat", "propose", "extract", "review", "repair", "plan"]
TurnCommand = Literal["message", "pause", "stop", "budget_stop"]
DiscussionMode = Literal[
    "explore", "clarify", "compare", "resolve_conflict",
    "answer", "summarize", "defer", "stop",
]
FindingOwner = Literal["pm", "rd", "external", "mixed", "unknown"]


@dataclass(frozen=True)
class Message:
    id: str
    role: Literal["user", "assistant"]
    text: str
    turn_id: str = ""
    sequence: int = 0
    is_control: bool = False
    public_sources: tuple[PublicSource, ...] = ()


@dataclass(frozen=True)
class TargetRef:
    kind: Literal["item", "add_op"]
    id: str


@dataclass(frozen=True)
class QuestionEvent:
    id: str
    turn_id: str
    message_id: str
    text: str
    target_item_id: str | None


@dataclass(frozen=True)
class Action:
    reply: str
    question: str | None = None
    target: TargetRef | None = None
    mode: DiscussionMode | None = None

    def __post_init__(self):
        if self.mode is None:
            object.__setattr__(self, "mode", "clarify" if self.question else "answer")


@dataclass(frozen=True)
class Proposal:
    patch: object
    action: Action
    action_warning: str | None = None


@dataclass(frozen=True)
class Preview:
    """Validated draft and rejected operations returned by the injected validator."""

    items: tuple[RequirementItem | str, ...]
    rejected_operations: tuple[RejectedOperation | str, ...] = ()
    applied_operations: tuple[AppliedOperation, ...] = ()


@dataclass(frozen=True)
class DiscoveryFinding:
    description: str
    owner: FindingOwner
    user_actionable: bool
    decision_impact: str
    evidence_ids: tuple[str, ...]
    item_ids: tuple[str, ...]
    suggested_mode: DiscussionMode | None
    recording_gap: bool = False
    public_lookup: bool = False


@dataclass(frozen=True)
class Review:
    verdict: Verdict
    summary: str
    findings: tuple[DiscoveryFinding, ...] = ()


@dataclass(frozen=True)
class ModelAttempt:
    stage: ModelStage
    elapsed_seconds: float
    error: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    http_status: int | None = None
    error_detail: str | None = None
    id: str = field(default_factory=lambda: uuid4().hex)


def merge_model_attempts(left, right):
    """Merge attempt updates by id.

    A non-empty ``right`` is appended onto ``left``, skipping ids already
    present. An empty ``right`` keeps ``left`` — it does not clear the channel.
    ``reset_turn`` clears with LangGraph ``Overwrite([])``, which bypasses this
    reducer. Use that (not ``[]``) when a checkpointed turn must start over.
    """
    left = list(left or [])
    if not right:
        return left
    seen = {attempt.id for attempt in left}
    merged = list(left)
    for attempt in right:
        if attempt.id not in seen:
            merged.append(attempt)
            seen.add(attempt.id)
    return merged


@dataclass(frozen=True)
class Recommendation:
    turn_id: str
    revision: int


@dataclass(frozen=True)
class Snapshot:
    items: tuple[RequirementItem | str, ...] = ()
    revision: int = 0
    messages: tuple[Message, ...] = ()
    questions: tuple[str, ...] = ()
    status: Status = "exploring"
    recommendation: Recommendation | None = None
    question_events: tuple[QuestionEvent, ...] = ()


@dataclass(frozen=True)
class TurnOutcome:
    snapshot: Snapshot
    response: str
    review: Review | None
    rejected_operations: tuple[RejectedOperation | str, ...]
    error: str | None
    control_event: SessionControlEvent | None = None
    applied_operations: tuple[AppliedOperation, ...] = ()
    action_warning: str | None = None
    model_attempts: tuple[ModelAttempt, ...] = ()
    action: Action | None = None
    review_before_plan_failure: Review | None = None
    public_lookup_status: str | None = None


@dataclass(frozen=True)
class Session:
    snapshot: Snapshot = Snapshot()
    latest_outcome: TurnOutcome | None = None
    last_control_event: SessionControlEvent | None = None


class DiscoveryGraphState(TypedDict, total=False):
    session_id: str
    turn_id: str
    committed_revision: int
    control_event: SessionControlEvent | None
    user_message: Message | None
    base: Snapshot
    previous_outcome: TurnOutcome | None
    public_sources: tuple[PublicSource, ...]
    public_lookup_approved: bool
    public_lookup_status: str
    scoped_knowledge: dict[str, object]
    raw_patch: object
    preview: Preview
    review: Review
    review_before_plan_failure: Review
    action: Action
    action_warning: str | None
    error: str
    transient_failure: bool
    committed_outcome: TurnOutcome
    confirm_decision: dict
    response: str
    model_attempts: Annotated[list[ModelAttempt], merge_model_attempts]
