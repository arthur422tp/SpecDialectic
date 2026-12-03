"""Compile the B and B+R per-turn graphs without a checkpointer."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from . import nodes
from .control import ControlIntent, SessionControlEvent, recognize_control
from .state import (
    Action,
    DiscoveryGraphState,
    Message,
    Preview,
    Proposal,
    Recommendation,
    Review,
    Session,
    Snapshot,
    TurnCommand,
    TurnOutcome,
)
from .validation import validate_domain_patch


class DiscoveryGraph:
    """Run one invocation per turn and retain committed snapshots in memory.

    Callers run turns and commands serially. Use a separate instance per arm.
    """

    def __init__(
        self,
        builder: StateGraph,
        sessions: dict[str, Session],
        control_intent: ControlIntent,
    ):
        self.graph = builder.compile()
        self._sessions = sessions
        self._control_intent = control_intent

    def turn(
        self,
        session_id: str,
        text: str | None = None,
        *,
        command: TurnCommand = "message",
    ) -> TurnOutcome:
        if command == "message":
            if text is None or not text.strip():
                raise ValueError("A message turn requires text")
        elif command not in ("pause", "stop", "budget_stop") or text is not None:
            raise ValueError("Expected a control command without message text")
        turn_id = uuid4().hex
        user_message = (
            Message(
                f"{turn_id}:user",
                "user",
                text,
                turn_id,
                len(self.export_snapshot(session_id).messages) + 1,
            )
            if text is not None
            else None
        )
        event = None
        if user_message is not None:
            intent = self._control_intent(user_message.text)
            if intent in ("pause", "stop"):
                event = SessionControlEvent(intent, "user_message", user_message.id)
                user_message = replace(user_message, is_control=True)
        elif command != "message":
            source = "experiment" if command == "budget_stop" else "command"
            event = SessionControlEvent(command, source)
        state = self.graph.invoke(
            {
                "session_id": session_id,
                "turn_id": turn_id,
                "control_event": event,
                "user_message": user_message,
                "model_attempts": [],
            }
        )
        return state["committed_outcome"]

    def export_snapshot(self, session_id: str) -> Snapshot:
        return self._sessions.get(session_id, Session()).snapshot

    def confirm(
        self, session_id: str, recommendation: Recommendation | None
    ) -> Snapshot:
        session = self._sessions.get(session_id, Session())
        snapshot = session.snapshot
        if (
            snapshot.status != "awaiting_confirmation"
            or recommendation is None
            or snapshot.recommendation != recommendation
        ):
            raise ValueError("Confirmation must match the latest recommendation")
        completed = replace(snapshot, status="completed", recommendation=None)
        event = SessionControlEvent(
            "confirm",
            "command",
            reviewed_turn_id=recommendation.turn_id,
            draft_revision=recommendation.revision,
        )
        self._sessions[session_id] = replace(
            session, snapshot=completed, last_control_event=event
        )
        return completed

    def resume(self, session_id: str) -> Snapshot:
        session = self._sessions.get(session_id, Session())
        snapshot = replace(session.snapshot, status="exploring", recommendation=None)
        event = SessionControlEvent(
            "resume", "command", draft_revision=snapshot.revision
        )
        self._sessions[session_id] = replace(
            session, snapshot=snapshot, last_control_event=event
        )
        return snapshot


def common_graph(
    sessions: dict[str, Session],
    validate: Callable[[DiscoveryGraphState], Preview] | None = None,
) -> StateGraph:
    def load_context(state: DiscoveryGraphState) -> DiscoveryGraphState:
        session = sessions.get(state["session_id"], Session())
        return {"base": session.snapshot, "previous_outcome": session.latest_outcome}

    builder = StateGraph(DiscoveryGraphState)
    builder.add_node("load_context", load_context)
    if validate is not None:
        builder.add_node("validate_patch", partial(nodes.validate_patch, validate=validate))
    builder.add_node("pause", nodes.pause_reply)
    builder.add_node("fallback", nodes.fallback)
    builder.add_node("commit_turn", partial(nodes.commit_turn, sessions=sessions))
    builder.add_node("render_response", nodes.render_response)
    builder.add_edge(START, "load_context")
    builder.add_edge("pause", "commit_turn")
    builder.add_edge("fallback", "commit_turn")
    builder.add_edge("commit_turn", "render_response")
    builder.add_edge("render_response", END)
    return builder


def route_on_error(builder: StateGraph, source: str, success: str) -> None:
    builder.add_conditional_edges(
        source,
        lambda state: "error" in state,
        {True: "fallback", False: success},
    )


def route_after_load(builder: StateGraph, proposal_node: str) -> None:
    builder.add_conditional_edges(
        "load_context",
        lambda state: state.get("control_event") is None,
        {True: proposal_node, False: "pause"},
    )


def build_a(
    *,
    reply: Callable[[DiscoveryGraphState], Action],
    control_intent: ControlIntent = recognize_control,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions)
    builder.add_node("chat_reply", partial(nodes.chat_reply, reply=reply))
    route_after_load(builder, "chat_reply")
    route_on_error(builder, "chat_reply", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent)


def build_b(
    *,
    propose: Callable[[DiscoveryGraphState], Proposal],
    validate: Callable[[DiscoveryGraphState], Preview] = validate_domain_patch,
    control_intent: ControlIntent = recognize_control,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions, validate)
    builder.add_node("propose_direct", partial(nodes.propose_direct, propose=propose))
    route_after_load(builder, "propose_direct")
    route_on_error(builder, "propose_direct", "validate_patch")
    route_on_error(builder, "validate_patch", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent)


def build_br(
    *,
    extract: Callable[[DiscoveryGraphState], object],
    validate: Callable[[DiscoveryGraphState], Preview] = validate_domain_patch,
    review: Callable[[DiscoveryGraphState], Review],
    plan: Callable[[DiscoveryGraphState], Action],
    control_intent: ControlIntent = recognize_control,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions, validate)
    builder.add_node("extract_patch", partial(nodes.extract_patch, extract=extract))
    builder.add_node("review_discovery", partial(nodes.review_discovery, review=review))
    builder.add_node("plan_and_reply", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("compose_confirmation", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("explain_blockers", nodes.blocked_reply)
    route_after_load(builder, "extract_patch")
    route_on_error(builder, "extract_patch", "validate_patch")
    route_on_error(builder, "validate_patch", "review_discovery")
    builder.add_conditional_edges(
        "review_discovery",
        lambda state: state["review"].verdict,
        {
            "continue": "plan_and_reply",
            "converged": "compose_confirmation",
            "blocked": "explain_blockers",
            "inconclusive": "fallback",
        },
    )
    route_on_error(builder, "plan_and_reply", "commit_turn")
    route_on_error(builder, "compose_confirmation", "commit_turn")
    builder.add_edge("explain_blockers", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent)
