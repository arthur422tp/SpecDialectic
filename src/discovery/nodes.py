"""Single-turn nodes with injected proposal, validation, review and planning."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import replace
from http.client import HTTPException
from typing import get_args

from langgraph.types import Overwrite

from .domain import RequirementItem, RequirementPatch, ReviseItem
from .export import verification_note
from .public_lookup import PublicSource
from .state import (
    Action,
    DiscoveryGraphState,
    DiscussionMode,
    Message,
    Preview,
    Proposal,
    QuestionEvent,
    Recommendation,
    Review,
    Session,
    Snapshot,
    Status,
    TargetRef,
    TurnOutcome,
)

EXPECTED_FAILURES = (OSError, ValueError, TypeError)


def emit_stage(stage: str) -> None:
    """Best-effort custom progress ping. No-op outside a streaming run."""
    try:
        from langgraph.config import get_stream_writer

        get_stream_writer()({"stage": stage})
    except Exception:
        return


_plan_delta: ContextVar[Callable[[str], None] | None] = ContextVar("plan_reply_delta", default=None)


def emit_reply_delta(text: str) -> None:
    """Forward one natural-language reply fragment while ``plan_and_reply`` runs.

    No-op for empty text, and no-op outside that node, so extract/review JSON
    cannot become token events.
    """
    if not isinstance(text, str) or text == "":
        return
    hook = _plan_delta.get()
    if hook is not None:
        hook(text)


def _write_reply_delta(text: str) -> None:
    try:
        from langgraph.config import get_stream_writer

        get_stream_writer()({"text": text})
    except Exception:
        return


def _published_attempts(model) -> dict:
    """State update published by ``model_step`` (new attempts only)."""
    get_update = getattr(model, "get_attempt_updates", None)
    update = get_update() if callable(get_update) else None
    if not isinstance(update, dict):
        return {}
    attempts = update.get("model_attempts") or []
    if not attempts:
        return {}
    return {"model_attempts": list(attempts)}


def model_failure(stage, error):
    status = getattr(error, "status", None)
    transient = isinstance(error, (TimeoutError, ConnectionError)) or (
        isinstance(error, OSError) and status is not None and (status in (408, 429) or 500 <= status < 600)
    )
    return {"error": f"{stage}: {type(error).__name__}", "transient_failure": transient}


class ActionValidationError(ValueError):
    """A model action violated a named application rule."""


def check_action(action: Action) -> None:
    if (
        not isinstance(action, Action)
        or not isinstance(action.reply, str)
        or not action.reply.strip()
    ):
        raise ActionValidationError("missing_reply")
    if action.mode not in get_args(DiscussionMode):
        raise ActionValidationError("invalid_action_mode")
    if action.mode == "stop" and action.question is not None:
        raise ActionValidationError("question_in_stop_action")
    if action.question is not None and (
        not isinstance(action.question, str)
        or not action.question.strip()
        or action.question not in action.reply
    ):
        raise ActionValidationError("question_missing_from_reply")
    if action.target is not None and (
        not isinstance(action.target, TargetRef)
        or action.target.kind not in ("item", "add_op")
        or not isinstance(action.target.id, str)
        or not action.target.id.strip()
    ):
        raise ActionValidationError("invalid_action_target")


def check_reviewed_action(action: Action, review: Review, preview: Preview) -> None:
    check_action(action)
    if review.verdict == "converged" and action.question is not None:
        raise ActionValidationError("question_in_convergence_summary")
    if action.question is not None and review.findings and not any(
        finding.user_actionable and (
            action.target is None or action.target.id in finding.item_ids
        )
        for finding in review.findings
    ):
        raise ActionValidationError("question_without_actionable_finding")
    if action.target is not None and (
        action.target.kind != "item"
        or not any(
            isinstance(item, RequirementItem) and item.id == action.target.id
            for item in preview.items
        )
    ):
        raise ActionValidationError("target_missing_from_preview")


def propose_direct(
    state: DiscoveryGraphState, propose: Callable[[DiscoveryGraphState], Proposal]
) -> DiscoveryGraphState:
    try:
        proposal = propose(state)
        if not isinstance(proposal, Proposal):
            raise ValueError("Invalid proposal")
        check_action(proposal.action)
    except EXPECTED_FAILURES as error:
        return {**model_failure("propose", error), **_published_attempts(propose)}
    return {
        "raw_patch": proposal.patch,
        "action": proposal.action,
        "action_warning": proposal.action_warning,
        **_published_attempts(propose),
    }


def chat_reply(
    state: DiscoveryGraphState, reply: Callable[[DiscoveryGraphState], Action]
) -> DiscoveryGraphState:
    try:
        action = reply(state)
        check_action(action)
    except EXPECTED_FAILURES as error:
        return {**model_failure("chat", error), **_published_attempts(reply)}
    return {"action": action, **_published_attempts(reply)}


def extract_patch(
    state: DiscoveryGraphState, extract: Callable[[DiscoveryGraphState], object]
) -> DiscoveryGraphState:
    try:
        return {"raw_patch": extract(state), **_published_attempts(extract)}
    except EXPECTED_FAILURES as error:
        return {**model_failure("extract", error), **_published_attempts(extract)}


def validate_patch(
    state: DiscoveryGraphState, validate: Callable[[DiscoveryGraphState], Preview]
) -> DiscoveryGraphState:
    try:
        preview = validate(state)
        if not isinstance(preview, Preview):
            raise ValueError("Invalid preview")
    except EXPECTED_FAILURES as error:
        return {"error": f"validate: {type(error).__name__}"}
    return {"preview": preview}


def review_discovery(
    state: DiscoveryGraphState, review: Callable[[DiscoveryGraphState], Review]
) -> DiscoveryGraphState:
    emit_stage("review")
    try:
        result = review(state)
        if (
            not isinstance(result, Review)
            or result.verdict
            not in ("continue", "converged", "blocked", "inconclusive")
            or not isinstance(result.summary, str)
            or not result.summary.strip()
        ):
            raise ValueError("Invalid review")
    except EXPECTED_FAILURES as error:
        return {
            **inconclusive(f"review: {type(error).__name__}"),
            **model_failure("review", error),
            **_published_attempts(review),
        }
    return {"review": result, **_published_attempts(review)}


def lookup_public_information(
    state: DiscoveryGraphState, lookup: Callable[[], tuple[PublicSource, ...]],
) -> DiscoveryGraphState:
    try:
        sources = lookup()
    except (OSError, ValueError, TypeError, HTTPException, KeyError, AttributeError):
        return {"public_lookup_status": "unavailable"}
    return {
        "public_sources": sources,
        "public_lookup_status": "results" if sources else "empty",
    }


def repair_recording_gaps(
    state: DiscoveryGraphState, repair: Callable[[DiscoveryGraphState], object],
    validate: Callable[[DiscoveryGraphState], Preview], max_attempts: int,
) -> DiscoveryGraphState:
    review = state["review"]
    gaps = tuple(finding for finding in review.findings if finding.recording_gap)
    preview = state["preview"]
    items = {item.id: item for item in preview.items if isinstance(item, RequirementItem)}
    allowed: dict[str, set[str]] = {}
    for finding in gaps:
        for item_id in finding.item_ids:
            allowed.setdefault(item_id, set()).update(finding.evidence_ids)
    # Reserve the final provider attempt for the planner.
    if len(state.get("model_attempts", ())) + 2 <= max_attempts and allowed:
        try:
            patch = RequirementPatch.model_validate(repair(state))
            recorded = _published_attempts(repair)
            seen = set()
            for op in patch.operations:
                if not isinstance(op, ReviseItem) or op.item_id not in allowed or op.item_id in seen:
                    raise ValueError("Unexpected repair target")
                old = items.get(op.item_id)
                if old is None or old.category != "open_question" or op.changes.get("category") not in (
                    "decision", "requirement", "context"
                ):
                    raise ValueError("Repair must resolve a recorded open question")
                evidence = allowed[op.item_id]
                if not set(op.changes.get("evidence_ids", ())).issubset(evidence | set(old.evidence_ids)):
                    raise ValueError("Unsupported repair evidence")
                for field in ("stance_evidence_ids", "verification_evidence_ids", "decision_reason_evidence_ids"):
                    if not set(op.changes.get(field, ())).issubset(evidence):
                        raise ValueError("Unsupported repair evidence axis")
                seen.add(op.item_id)
            if seen != allowed.keys():
                raise ValueError("Incomplete repair")
            repaired = validate({
                **state, "base": replace(state["base"], items=preview.items),
                "raw_patch": patch.model_dump(mode="json"),
            })
            if repaired.rejected_operations or len(repaired.applied_operations) != len(seen):
                raise ValueError("Repair did not validate")
            return {
                "preview": replace(
                    repaired, applied_operations=preview.applied_operations + repaired.applied_operations,
                    rejected_operations=preview.rejected_operations,
                ),
                "review": replace(review, findings=tuple(f for f in review.findings if not f.recording_gap)),
                **recorded,
            }
        except EXPECTED_FAILURES as error:
            warning = f"recording_repair: {type(error).__name__}"
            failure = model_failure("recording_repair", error)
            recorded = _published_attempts(repair)
            if failure["transient_failure"]:
                return {**failure, "action_warning": warning,
                        "review": replace(review, verdict="inconclusive"), **recorded}
    else:
        warning = "recording_repair: not_attempted"
        recorded = {}
    if review.verdict == "converged":
        return {"review": replace(review, verdict="inconclusive"), "action_warning": warning, **recorded}
    return {"action_warning": warning, **recorded}


def plan_and_reply(
    state: DiscoveryGraphState, plan: Callable[[DiscoveryGraphState], Action]
) -> DiscoveryGraphState:
    emit_stage("plan")
    token = _plan_delta.set(_write_reply_delta)
    try:
        try:
            action = plan(state)
            check_reviewed_action(action, state["review"], state["preview"])
        except EXPECTED_FAILURES as error:
            return {
                **inconclusive(f"plan: {type(error).__name__}", state["review"]),
                **model_failure("plan", error),
                **_published_attempts(plan),
            }
        return {"action": action, **_published_attempts(plan)}
    finally:
        _plan_delta.reset(token)


def inconclusive(error: str, review: Review | None = None) -> DiscoveryGraphState:
    result = replace(review, verdict="inconclusive") if review else Review("inconclusive", "")
    state: DiscoveryGraphState = {"review": result, "error": error}
    if review is not None:
        state["review_before_plan_failure"] = review
    return state


def reset_turn(state: DiscoveryGraphState) -> DiscoveryGraphState:
    return {
        "error": None,
        "review": None,
        "preview": None,
        "action": None,
        "action_warning": None,
        "raw_patch": None,
        "committed_outcome": None,
        "response": None,
        "transient_failure": None,
        "review_before_plan_failure": None,
        "public_sources": None,
        "public_lookup_status": None,
        "scoped_knowledge": None,
        "model_attempts": Overwrite([]),
    }


def pause_reply(state: DiscoveryGraphState) -> DiscoveryGraphState:
    event = state["control_event"]
    if event is not None and event.kind == "budget_stop":
        return {"action": Action("The experiment reached its interaction budget.", mode="stop")}
    return {"action": Action("Discussion paused. The draft can still be exported.", mode="stop")}


def blocked_reply(state: DiscoveryGraphState) -> DiscoveryGraphState:
    return {"action": Action(f"Discussion is blocked. {state['review'].summary}", mode="defer")}


def fallback(state: DiscoveryGraphState) -> DiscoveryGraphState:
    if state.get("transient_failure"):
        return {"action": Action("已保留你的訊息。服務暫時無法回應，你可以直接繼續對話。", mode="defer")}
    if str(state.get("action_warning") or "").startswith("recording_repair:"):
        return {"action": Action("這輪有已回答的問題尚未同步到草稿。你的回答已保留，不需要重答。", mode="defer")}
    if state.get("preview") is not None:
        return {
            "action": Action(
                "The next discussion step is uncertain. The draft can still be exported.",
                mode="defer",
            )
        }
    return {
        "action": Action(
            "Your message was kept. The draft could not be updated this turn.", mode="defer"
        )
    }


def commit_turn(
    state: DiscoveryGraphState, sessions: dict[str, Session]
) -> DiscoveryGraphState:
    base = state["base"]
    preview = state.get("preview") or Preview(base.items)
    action = state["action"]
    review = state.get("review")
    user_message = state["user_message"]
    turn_id = state["turn_id"]
    event = state.get("control_event")
    # Checkpoint resume reloads tuples as lists. Compare and store tuples.
    base_items = tuple(base.items)
    preview_items = tuple(preview.items)
    changed = preview_items != base_items
    revision = base.revision + int(changed)

    reply = action.reply
    status: Status = "exploring"
    recommendation = None
    if review and review.verdict == "converged":
        status = "awaiting_confirmation"
        recommendation = Recommendation(turn_id, revision)
        reply += "\n\nPlease confirm this draft, or continue the discussion."
    elif review and (review.verdict == "blocked" or (
        review.verdict == "inconclusive" and not state.get("transient_failure")
    )):
        status = "paused"
    elif event is not None or (bool(state.get("error")) and not state.get("transient_failure")) or action.mode == "stop":
        status = "paused"
        if (
            event is not None
            and event.kind == "budget_stop"
            and base.status == "completed"
        ):
            status = "completed"

    if changed:
        lines = []
        for item in preview_items:
            if isinstance(item, RequirementItem):
                lines.append(f"- {item.content}")
                if note := verification_note(item):
                    lines.append(f"  {note}")
            else:
                lines.append(f"- {item}")
        items = "\n".join(lines) or "- (empty)"
        reply += f"\n\nSaved draft (revision {revision}):\n{items}"

    messages = tuple(base.messages) + ((user_message,) if user_message else ())
    assistant_message = Message(
        f"{turn_id}:assistant",
        "assistant",
        reply,
        turn_id,
        len(messages) + 1,
        is_control=event is not None,
        public_sources=tuple(state.get("public_sources") or ()),
    )
    messages += (assistant_message,)
    questions = tuple(base.questions)
    question_events = tuple(base.question_events)
    target_id = None
    action_warning = state.get("action_warning")
    target = action.target
    if target is not None:
        if target.kind == "item" and any(
            isinstance(item, RequirementItem) and item.id == target.id
            for item in preview.items
        ):
            target_id = target.id
        elif target.kind == "add_op":
            target_id = next(
                (
                    op.item_id
                    for op in preview.applied_operations
                    if op.op_id == target.id and op.kind == "add"
                ),
                None,
            )
        if target_id is None:
            action_warning = "invalid_action_target"
    if action.question is not None:
        questions += (action.question,)
        question_events += (
            QuestionEvent(
                f"{turn_id}:question",
                turn_id,
                messages[-1].id,
                action.question,
                target_id,
            ),
        )

    snapshot = Snapshot(
        preview_items,
        revision,
        messages,
        questions,
        status,
        recommendation,
        question_events,
    )
    outcome = TurnOutcome(
        snapshot,
        reply,
        review,
        tuple(preview.rejected_operations),
        state.get("error"),
        event,
        tuple(preview.applied_operations),
        action_warning,
        tuple(state.get("model_attempts", ())),
        replace(action, target=TargetRef("item", target_id) if target_id else None),
        state.get("review_before_plan_failure"),
        state.get("public_lookup_status"),
    )
    session = sessions.get(state["session_id"], Session())
    sessions[state["session_id"]] = Session(
        snapshot, outcome, event or session.last_control_event
    )
    return {"committed_outcome": outcome, "committed_revision": revision}


def render_response(state: DiscoveryGraphState) -> DiscoveryGraphState:
    return {"response": state["committed_outcome"].response}
