"""Compile B and B+R per-turn graphs (one run per turn; optional checkpointer; turn-local interrupt gates; confirm falls back to DiscoveryGraph.confirm if no checkpoint)."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import partial
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import nodes
from .checkpointing import abandon_pending_thread, pending_interrupts
from .control import ControlIntent, SessionControlEvent, recognize_control
from .public_lookup import PublicSource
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
from .transport import TurnCancelled, turn_cancel
from .validation import validate_domain_patch

# Node names from graph.stream(updates) mapped to progress stage labels.
_PROGRESS_STAGES = {
    "load_context": "load",
    "reset_turn": "reset",
    "retrieve_knowledge": "retrieve",
    "extract_patch": "extract",
    "propose_direct": "propose",
    "chat_reply": "chat",
    "validate_patch": "validate",
    "run_review_graph": "review",
    "plan_and_reply": "plan",
    "compose_confirmation": "plan",
    "explain_blockers": "block",
    "lookup_gate": "lookup",
    "lookup_public_information": "lookup",
    "pause": "pause",
    "fallback": "fallback",
    "commit_turn": "commit",
    "render_response": "render",
    "confirm_gate": "confirm",
    "apply_confirm_decision": "confirm",
}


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
        configurable: dict | None = None,
    ) -> TurnOutcome:
        payload, config = self._prepare_turn(session_id, text, command, configurable)
        state = self.graph.invoke(payload, config)
        return self._outcome_from_invoke(session_id, state)

    def stream_turn(
        self,
        session_id: str,
        text: str | None = None,
        *,
        command: TurnCommand = "message",
        configurable: dict | None = None,
    ) -> Iterator[tuple[str, object]]:
        """Yield progress, plan reply tokens, then ("done", TurnOutcome).

        Streams with stream_mode=["updates", "custom"]. graph.stream is synchronous.
        Async ASGI routes must not iterate this on the event loop; consume it from
        a worker thread (asyncio.to_thread) and push events back. Custom ``text``
        payloads become ("token", {"text"}) and are only written during plan reply.
        """
        payload, config = self._prepare_turn(session_id, text, command, configurable)
        outcome = None
        interrupted = False
        try:
            for mode, data in self.graph.stream(
                payload, config, stream_mode=["updates", "custom"],
            ):
                if self._turn_was_cancelled(session_id):
                    raise TurnCancelled()
                if mode == "custom":
                    if isinstance(data, dict):
                        stage = data.get("stage")
                        text_delta = data.get("text")
                        if isinstance(text_delta, str) and text_delta and not stage:
                            yield ("token", {"text": text_delta})
                            continue
                        if isinstance(stage, str) and stage:
                            yield ("progress", {"stage": stage})
                    continue
                if mode != "updates" or not isinstance(data, dict):
                    continue
                if "__interrupt__" in data:
                    interrupted = True
                for node, update in data.items():
                    if node == "__interrupt__":
                        continue
                    yield ("progress", {"stage": _PROGRESS_STAGES.get(node, node)})
                    if isinstance(update, dict) and update.get("committed_outcome") is not None:
                        outcome = update["committed_outcome"]
        except TurnCancelled:
            self._abandon_cancelled(session_id)
            raise
        if outcome is None and self._checkpointer is not None:
            snapshot = self.graph.get_state(
                {"configurable": {"thread_id": str(session_id)}}
            )
            values = snapshot.values or {}
            if values.get("committed_outcome") is not None and not snapshot.interrupts:
                outcome = values["committed_outcome"]
            elif snapshot.interrupts:
                interrupted = True
        if outcome is None:
            outcome = self._outcome_from_invoke(
                session_id,
                {"__interrupt__": True} if interrupted else {},
            )
        if self._turn_was_cancelled(session_id):
            raise TurnCancelled()
        yield ("done", outcome)

    def _turn_was_cancelled(self, session_id):
        cancel = turn_cancel.get()
        if cancel is None or not cancel.is_set():
            return False
        self._abandon_cancelled(session_id)
        return True

    def _abandon_cancelled(self, session_id):
        abandon_pending_thread(self._checkpointer, session_id)

    def _prepare_turn(self, session_id, text, command, configurable):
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
        payload = {
            "session_id": session_id,
            "turn_id": turn_id,
            "control_event": event,
            "user_message": user_message,
            "model_attempts": [],
            "public_lookup_approved": False,
        }
        if (
            command == "message"
            and self._checkpointer is not None
            and pending_interrupts(self.graph, session_id)
        ):
            abandon_pending_thread(self._checkpointer, session_id)
        return payload, self._invoke_config(session_id, configurable)

    def resume_interrupt(self, session_id: str, value: dict) -> TurnOutcome:
        if self._checkpointer is None:
            raise ValueError("這次搜尋邀請已失效。")
        try:
            state = self.graph.invoke(
                Command(resume=value),
                {"configurable": {"thread_id": str(session_id)}},
            )
        except TurnCancelled:
            self._abandon_cancelled(session_id)
            raise
        if self._turn_was_cancelled(session_id):
            raise TurnCancelled()
        return self._outcome_from_invoke(session_id, state)

    def _invoke_config(self, session_id: str, configurable: dict | None):
        extra = dict(configurable or {})
        if self._checkpointer is None and not extra:
            return None
        return {"configurable": {**extra, "thread_id": str(session_id)}}

    def _outcome_from_invoke(self, session_id: str, state: dict) -> TurnOutcome:
        if state.get("__interrupt__") and state.get("committed_outcome") is None:
            return TurnOutcome(self.export_snapshot(session_id), "", None, (), None)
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


def confirm_gate(state: DiscoveryGraphState) -> DiscoveryGraphState:
    recommendation = state["committed_outcome"].snapshot.recommendation
    payload = {
        "kind": "confirm",
        "recommendation": {
            "turn_id": recommendation.turn_id,
            "revision": recommendation.revision,
        },
    }
    decision = interrupt(payload)
    return {"confirm_decision": decision}


def apply_confirm_decision(state: DiscoveryGraphState, sessions: dict[str, Session]) -> dict:
    decision = state.get("confirm_decision")
    submitted = decision.get("recommendation") if isinstance(decision, dict) else None
    session_id = state["session_id"]
    session = sessions.get(session_id, Session())
    snapshot = session.snapshot
    recommendation = snapshot.recommendation
    matched = (
        isinstance(submitted, dict)
        and recommendation is not None
        and submitted.get("turn_id") == recommendation.turn_id
        and submitted.get("revision") == recommendation.revision
    )
    if snapshot.status != "awaiting_confirmation" or not matched:
        raise ValueError("草稿已更新，請確認目前顯示的版本。")
    completed = replace(snapshot, status="completed", recommendation=None)
    event = SessionControlEvent(
        "confirm",
        "command",
        reviewed_turn_id=recommendation.turn_id,
        draft_revision=recommendation.revision,
    )
    sessions[session_id] = replace(session, snapshot=completed, last_control_event=event)
    return {}


def common_graph(
    sessions: dict[str, Session],
    validate: Callable[[DiscoveryGraphState], Preview] | None = None,
    *,
    interrupt_confirm: bool = False,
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
    if interrupt_confirm:
        builder.add_node("confirm_gate", confirm_gate)
        builder.add_node(
            "apply_confirm_decision",
            partial(apply_confirm_decision, sessions=sessions),
        )

        def after_render(state: DiscoveryGraphState) -> str:
            outcome = state.get("committed_outcome")
            snapshot = getattr(outcome, "snapshot", None)
            if snapshot is not None and snapshot.status == "awaiting_confirmation":
                return "confirm_gate"
            return END

        builder.add_conditional_edges(
            "render_response", after_render, ["confirm_gate", END],
        )
        builder.add_edge("confirm_gate", "apply_confirm_decision")
        builder.add_edge("apply_confirm_decision", END)
    else:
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


# Fields the review subgraph may change. The parent wrapper publishes only
# values that differ from its input, plus attempt ids the child did not already
# have. The child is invoked directly (not mounted as a LangGraph subgraph
# node) so a parent checkpointer cannot re-apply the child's accumulated
# model_attempts through the shared reducer.
_REVIEW_INCREMENT_KEYS = (
    "review",
    "preview",
    "error",
    "transient_failure",
    "action_warning",
    "review_before_plan_failure",
)


def build_review_graph(
    *,
    review: Callable[[DiscoveryGraphState], Review],
    repair: Callable[[DiscoveryGraphState], object] | None = None,
    validate: Callable[[DiscoveryGraphState], Preview] = validate_domain_patch,
    max_attempts: int = 4,
):
    """Review, then recording-gap repair. Lookup stays on the parent graph."""
    builder = StateGraph(DiscoveryGraphState)
    builder.add_node("review_discovery", partial(nodes.review_discovery, review=review))
    builder.add_edge(START, "review_discovery")

    def route_after_review(state: DiscoveryGraphState) -> str:
        result = state["review"]
        if (
            repair is not None
            and result.verdict in ("continue", "converged")
            and any(finding.recording_gap for finding in result.findings)
        ):
            return "repair_recording_gaps"
        return END

    if repair is not None:
        builder.add_node(
            "repair_recording_gaps",
            partial(
                nodes.repair_recording_gaps,
                repair=repair,
                validate=validate,
                max_attempts=max_attempts,
            ),
        )
        builder.add_edge("repair_recording_gaps", END)
        builder.add_conditional_edges(
            "review_discovery",
            route_after_review,
            ["repair_recording_gaps", END],
        )
    else:
        builder.add_edge("review_discovery", END)
    return builder.compile()


def _incremental_review_update(before: DiscoveryGraphState, after: DiscoveryGraphState) -> dict:
    update = {}
    for key in _REVIEW_INCREMENT_KEYS:
        if key in after and after.get(key) != before.get(key):
            update[key] = after[key]
    seen = {attempt.id for attempt in before.get("model_attempts") or ()}
    fresh = [
        attempt
        for attempt in after.get("model_attempts") or ()
        if attempt.id not in seen
    ]
    if fresh:
        update["model_attempts"] = fresh
    return update


def _review_graph_node(compiled):
    def run_review_graph(state: DiscoveryGraphState) -> dict:
        nodes.emit_stage("review")
        child_state = dict(state)
        child_state["model_attempts"] = list(state.get("model_attempts") or ())
        return _incremental_review_update(state, compiled.invoke(child_state))

    return run_review_graph


def lookup_gate(state: DiscoveryGraphState) -> DiscoveryGraphState:
    decision = interrupt({"kind": "lookup", "offer": state["turn_id"]})
    if not isinstance(decision, dict):
        decision = {}
    return {
        "public_lookup_approved": decision.get("decision") == "approve",
        "public_lookup_status": None,
    }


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
    builder = common_graph(
        sessions, validate, interrupt_confirm=checkpointer is not None,
    )
    builder.add_node("extract_patch", partial(nodes.extract_patch, extract=extract))
    review_graph = build_review_graph(
        review=review, repair=repair, validate=validate, max_attempts=max_attempts,
    )
    builder.add_node("run_review_graph", _review_graph_node(review_graph))
    builder.add_node("plan_and_reply", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("compose_confirmation", partial(nodes.plan_and_reply, plan=plan))
    builder.add_node("explain_blockers", nodes.blocked_reply)
    entry = "extract_patch"
    if retrieve is not None or configurable_retrieve:
        entry = "retrieve_knowledge"
        builder.add_node(entry, _retrieve_node(retrieve))
        builder.add_edge(entry, "extract_patch")
    route_after_load(builder, entry)
    route_on_error(builder, "extract_patch", "validate_patch")
    route_on_error(builder, "validate_patch", "run_review_graph")
    routes = {
        "continue": "plan_and_reply",
        "converged": "compose_confirmation",
        "blocked": "explain_blockers",
        "inconclusive": "fallback",
    }

    def after_review(state: DiscoveryGraphState) -> str:
        result = state["review"]
        if lookup is not None and len(state.get("model_attempts", ())) < max_attempts and result.verdict in ("continue", "converged") and any(
            finding.public_lookup and not finding.user_actionable and not finding.recording_gap
            for finding in result.findings
        ):
            return "lookup_gate"
        return routes[result.verdict]

    destinations = list(routes.values())
    if lookup is not None:
        destinations.append("lookup_gate")
        builder.add_node("lookup_gate", lookup_gate)

        def after_lookup_gate(state: DiscoveryGraphState) -> str:
            if state.get("public_lookup_approved"):
                return "lookup_public_information"
            return routes[state["review"].verdict]

        builder.add_conditional_edges(
            "lookup_gate",
            after_lookup_gate,
            ["lookup_public_information", *routes.values()],
        )
        builder.add_node("lookup_public_information", partial(nodes.lookup_public_information, lookup=lookup))
        builder.add_conditional_edges(
            "lookup_public_information", lambda state: routes[state["review"].verdict],
            list(routes.values()),
        )
    builder.add_conditional_edges("run_review_graph", after_review, destinations)
    route_on_error(builder, "plan_and_reply", "commit_turn")
    route_on_error(builder, "compose_confirmation", "commit_turn")
    builder.add_edge("explain_blockers", "commit_turn")
    return DiscoveryGraph(builder, sessions, control_intent, checkpointer)
