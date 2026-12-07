"""Compile B and B+R per-turn graphs (one run per turn; optional checkpointer)."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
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
from .public_lookup import PublicSource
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
        checkpointer=None,
    ):
        self.graph = builder.compile(
            **({} if checkpointer is None else {"checkpointer": checkpointer})
        )
        self._sessions = sessions
        self._control_intent = control_intent
        self._checkpointer = checkpointer

    def turn(
        self,
        session_id: str,
        text: str | None = None,
        *,
        command: TurnCommand = "message",
        lookup_turn_id: str | None = None,
        configurable: dict | None = None,
    ) -> TurnOutcome:
        if lookup_turn_id is not None:
            session = self._sessions.get(session_id, Session())
            messages = session.snapshot.messages
            previous = session.latest_outcome
            if (
                text is not None or command != "message"
                or session.snapshot.status not in ("exploring", "awaiting_confirmation")
                or not messages or messages[-1].turn_id != lookup_turn_id
                or previous is None or previous.public_lookup_status != "offered"
            ):
                raise ValueError("這次搜尋邀請已失效。")
        elif command == "message":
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
        payload = {
            "session_id": session_id,
            "turn_id": turn_id,
            "control_event": event,
            "user_message": user_message,
            "model_attempts": [],
            "public_lookup_approved": lookup_turn_id is not None,
        }
        extra = dict(configurable or {})
        config = (
            {"configurable": {"thread_id": str(session_id), **extra}}
            if self._checkpointer is not None or extra
            else None
        )
        state = self.graph.invoke(payload, config)
        return state["committed_outcome"]

    def export_session(self, session_id: str) -> Session:
        return self._sessions.get(session_id, Session())

    def restore_session(self, session_id: str, session: Session) -> None:
        self._sessions[session_id] = session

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
    builder.add_node("reset_turn", nodes.reset_turn)
    if validate is not None:
        builder.add_node("validate_patch", partial(nodes.validate_patch, validate=validate))
    builder.add_node("pause", nodes.pause_reply)
    builder.add_node("fallback", nodes.fallback)
    builder.add_node("commit_turn", partial(nodes.commit_turn, sessions=sessions))
    builder.add_node("render_response", nodes.render_response)
    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "reset_turn")
    builder.add_edge("pause", "commit_turn")
    builder.add_edge("fallback", "commit_turn")
    builder.add_edge("commit_turn", "render_response")
    builder.add_edge("render_response", END)
    return builder


def route_on_error(builder: StateGraph, source: str, success: str) -> None:
    builder.add_conditional_edges(
        source,
        lambda state: bool(state.get("error")),
        {True: "fallback", False: success},
    )


def route_after_load(builder: StateGraph, proposal_node: str) -> None:
    builder.add_conditional_edges(
        "reset_turn",
        lambda state: state.get("control_event") is None,
        {True: proposal_node, False: "pause"},
    )


def build_a(
    *,
    reply: Callable[[DiscoveryGraphState], Action],
    control_intent: ControlIntent = recognize_control,
    checkpointer=None,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions)
    builder.add_node("chat_reply", partial(nodes.chat_reply, reply=reply))
    route_after_load(builder, "chat_reply")
    route_on_error(builder, "chat_reply", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent, checkpointer)


def _retrieve_node(fallback: Callable[[str], dict] | None):
    def retrieve_knowledge(state: DiscoveryGraphState, config: RunnableConfig):
        configurable = config.get("configurable") or {} if isinstance(config, dict) else {}
        if isinstance(configurable, dict) and "retrieve" in configurable:
            retrieve = configurable.get("retrieve")
        else:
            retrieve = fallback
        if retrieve is None:
            return {}
        message = state.get("user_message")
        return {"scoped_knowledge": retrieve(message.text if message else "")}

    return retrieve_knowledge


def build_b(
    *,
    propose: Callable[[DiscoveryGraphState], Proposal],
    validate: Callable[[DiscoveryGraphState], Preview] = validate_domain_patch,
    control_intent: ControlIntent = recognize_control,
    checkpointer=None,
    retrieve: Callable[[str], dict] | None = None,
    configurable_retrieve: bool = False,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions, validate)
    builder.add_node("propose_direct", partial(nodes.propose_direct, propose=propose))
    entry = "propose_direct"
    if retrieve is not None or configurable_retrieve:
        entry = "retrieve_knowledge"
        builder.add_node(entry, _retrieve_node(retrieve))
        builder.add_edge(entry, "propose_direct")
    route_after_load(builder, entry)
    route_on_error(builder, "propose_direct", "validate_patch")
    route_on_error(builder, "validate_patch", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent, checkpointer)


def build_br(
    *,
    extract: Callable[[DiscoveryGraphState], object],
    validate: Callable[[DiscoveryGraphState], Preview] = validate_domain_patch,
    review: Callable[[DiscoveryGraphState], Review],
    plan: Callable[[DiscoveryGraphState], Action],
    repair: Callable[[DiscoveryGraphState], object] | None = None,
    lookup: Callable[[], tuple[PublicSource, ...]] | None = None,
    max_attempts: int = 4,
    retrieve: Callable[[str], dict[str, object]] | None = None,
    configurable_retrieve: bool = False,
    control_intent: ControlIntent = recognize_control,
    checkpointer=None,
) -> DiscoveryGraph:
    sessions: dict[str, Session] = {}
    builder = common_graph(sessions, validate)
    builder.add_node("extract_patch", partial(nodes.extract_patch, extract=extract))
    builder.add_node("review_discovery", partial(nodes.review_discovery, review=review))
    builder.add_node("plan_and_reply", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("compose_confirmation", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("explain_blockers", nodes.blocked_reply)
    entry = "extract_patch"
    if retrieve is not None or configurable_retrieve:
        entry = "retrieve_knowledge"
        builder.add_node(entry, _retrieve_node(retrieve))
        builder.add_edge(entry, "extract_patch")
    if lookup is None:
        route_after_load(builder, entry)
    else:
        builder.add_conditional_edges(
            "reset_turn",
            lambda state: "lookup" if state.get("public_lookup_approved")
            else "pause" if state.get("control_event") else "extract",
            {"lookup": "lookup_public_information", "pause": "pause", "extract": entry},
        )
    route_on_error(builder, "extract_patch", "validate_patch")
    route_on_error(builder, "validate_patch", "review_discovery")
    routes = {
        "continue": "plan_and_reply",
        "converged": "compose_confirmation",
        "blocked": "explain_blockers",
        "inconclusive": "fallback",
    }

    def after_review(state: DiscoveryGraphState) -> str:
        review = state["review"]
        if repair is not None and review.verdict in ("continue", "converged") and any(
            finding.recording_gap for finding in review.findings
        ):
            return "repair_recording_gaps"
        return after_repair(state)

    def after_repair(state: DiscoveryGraphState) -> str:
        review = state["review"]
        if lookup is not None and len(state.get("model_attempts", ())) < max_attempts and review.verdict in ("continue", "converged") and any(
            finding.public_lookup and not finding.user_actionable and not finding.recording_gap
            for finding in review.findings
        ):
            return "offer_public_lookup"
        return routes[review.verdict]

    destinations = list(routes.values())
    if lookup is not None:
        destinations.append("offer_public_lookup")
        builder.add_node("offer_public_lookup", lambda _: {"public_lookup_status": "offered"})
        builder.add_conditional_edges(
            "offer_public_lookup", lambda state: routes[state["review"].verdict],
            list(routes.values()),
        )
        builder.add_node("lookup_public_information", partial(nodes.lookup_public_information, lookup=lookup))
        builder.add_conditional_edges(
            "lookup_public_information", lambda state: routes[state["review"].verdict],
            list(routes.values()),
        )
    if repair is not None:
        destinations.append("repair_recording_gaps")
        builder.add_node("repair_recording_gaps", partial(
            nodes.repair_recording_gaps, repair=repair, validate=validate, max_attempts=max_attempts,
        ))
        builder.add_conditional_edges(
            "repair_recording_gaps", after_repair,
            [node for node in destinations if node != "repair_recording_gaps"],
        )
    builder.add_conditional_edges("review_discovery", after_review, destinations)
    route_on_error(builder, "plan_and_reply", "commit_turn")
    route_on_error(builder, "compose_confirmation", "commit_turn")
    builder.add_edge("explain_blockers", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent, checkpointer)
