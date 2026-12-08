import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from discovery.checkpointing import abandon_pending_thread, pending_interrupts
from discovery.llm import build_model_br, build_web_graph
from discovery.state import ModelAttempt
from discovery.web import PilotSession


class _S(TypedDict, total=False):
    n: int


class InterruptHelperTests(unittest.TestCase):
    def test_pending_interrupts_and_abandon(self):
        def gate(state: _S):
            interrupt({"kind": "lookup", "offer": "abc"})
            return {"n": 1}

        builder = StateGraph(_S)
        builder.add_node("gate", gate)
        builder.add_edge(START, "gate")
        builder.add_edge("gate", END)
        saver = InMemorySaver()
        graph = builder.compile(checkpointer=saver)
        cfg_thread = "helper-thread"
        graph.invoke({"n": 0}, {"configurable": {"thread_id": cfg_thread}})
        pending = pending_interrupts(graph, cfg_thread)
        self.assertEqual(pending[0].value["kind"], "lookup")
        abandon_pending_thread(saver, cfg_thread)
        self.assertEqual(pending_interrupts(graph, cfg_thread), ())

    def test_abandon_pending_thread_none_is_noop(self):
        abandon_pending_thread(None, "missing-thread")

    def test_build_model_br_defaults_to_allowlisted_saver(self):
        graph = build_model_br(lambda prompt, raw: '{"operations":[]}', lookup=lambda: ())
        self._assert_allowlisted_saver(graph._checkpointer)

    def test_build_web_graph_defaults_to_allowlisted_saver(self):
        def model(prompt, raw):
            return '{"operations":[]}'

        self._assert_allowlisted_saver(build_web_graph("br", model, lookup=lambda: ())._checkpointer)
        self._assert_allowlisted_saver(build_web_graph("b", model)._checkpointer)

    def _assert_allowlisted_saver(self, saver):
        self.assertIsInstance(saver, InMemorySaver)
        attempt = ModelAttempt(id="attempt-1", stage="review", elapsed_seconds=0.25)
        with patch.dict(os.environ, {"LANGGRAPH_STRICT_MSGPACK": "true"}):
            kind, payload = saver.serde.dumps_typed(attempt)
            self.assertEqual(saver.serde.loads_typed((kind, payload)), attempt)
        allowed = saver.serde._allowed_msgpack_modules
        self.assertIn(("discovery.state", "ModelAttempt"), allowed)


def _lookup_review(context):
    return json.dumps({
        "verdict": "continue",
        "rationale": "Need docs.",
        "findings": [
            {
                "description": "The requester can name the audience.",
                "owner": "pm",
                "user_actionable": True,
                "decision_impact": "Who the first release is for.",
                "evidence_ids": [context["current_message"]["id"]],
                "item_ids": [],
                "suggested_mode": "clarify",
                "public_lookup": False,
            },
            {
                "description": "Public docs may change options.",
                "owner": "rd",
                "user_actionable": False,
                "decision_impact": "Provider options.",
                "evidence_ids": [context["current_message"]["id"]],
                "item_ids": [],
                "suggested_mode": None,
                "public_lookup": True,
            },
        ],
    })


class LookupGateTests(unittest.TestCase):
    def test_message_interrupts_before_lookup_and_approve_runs_provider(self):
        planner_contexts = []

        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                return _lookup_review(context)
            if "Follow the review" in prompt:
                planner_contexts.append(context)
                return '{"mode":"clarify","reply":"After lookup. Q?","question":"Q?","target":null}'
            return '{"operations":[]}'

        lookup = Mock(return_value=())
        graph = build_model_br(model, lookup=lookup)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "Need public coverage?"})
        self.assertIsNotNone(view["lookup_offer"])
        lookup.assert_not_called()
        self.assertEqual(planner_contexts, [])
        session.apply({"action": "lookup", "lookup_offer": view["lookup_offer"]})
        lookup.assert_called_once_with()
        self.assertTrue(planner_contexts)

    def test_skip_lookup_resumes_planner_without_provider(self):
        planner_contexts = []

        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                return _lookup_review(context)
            if "Follow the review" in prompt:
                planner_contexts.append(context)
                return '{"mode":"clarify","reply":"Skipped lookup. Q?","question":"Q?","target":null}'
            return '{"operations":[]}'

        lookup = Mock()
        graph = build_model_br(model, lookup=lookup)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "Need public coverage?"})
        self.assertEqual(planner_contexts, [])
        offer = view["lookup_offer"]
        self.assertIsNotNone(offer)
        session.apply({"action": "skip_lookup", "lookup_offer": offer})
        lookup.assert_not_called()
        self.assertTrue(planner_contexts)
        self.assertIsNone(session.view()["lookup_offer"])


class ConfirmGateTests(unittest.TestCase):
    def test_confirm_resume_completes_and_second_resume_rejected(self):
        def model(prompt, raw):
            if "Independently evaluate" in prompt:
                return json.dumps({
                    "verdict": "converged",
                    "rationale": "Done.",
                    "findings": [],
                })
            if "Follow the review" in prompt:
                return '{"mode":"summarize","reply":"Ready."}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=None)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "We agree on daily counts."})
        self.assertEqual(view["status"], "awaiting_confirmation")
        self.assertIsNotNone(view["recommendation"])
        pending = pending_interrupts(graph.graph, session.id)
        self.assertEqual(pending[0].value["kind"], "confirm")
        done = session.apply({
            "action": "confirm",
            "recommendation": view["recommendation"],
        })
        self.assertEqual(done["status"], "completed")
        self.assertEqual(pending_interrupts(graph.graph, session.id), ())
        with self.assertRaisesRegex(ValueError, "失效|更新|拒絕|無法"):
            session.apply({
                "action": "confirm",
                "recommendation": view["recommendation"],
            })

    def test_confirm_fallback_without_pending_interrupt(self):
        def model(prompt, raw):
            if "Independently evaluate" in prompt:
                return json.dumps({"verdict": "converged", "rationale": "Done.", "findings": []})
            if "Follow the review" in prompt:
                return '{"mode":"summarize","reply":"Ready."}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=None)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "We agree on daily counts."})
        abandon_pending_thread(graph._checkpointer, session.id)
        self.assertEqual(pending_interrupts(graph.graph, session.id), ())
        done = session.apply({
            "action": "confirm",
            "recommendation": view["recommendation"],
        })
        self.assertEqual(done["status"], "completed")


class AbandonPendingTests(unittest.TestCase):
    def test_new_message_abandons_lookup_offer(self):
        calls = {"n": 0}

        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                calls["n"] += 1
                if calls["n"] == 1:
                    return _lookup_review(context)
                return json.dumps({
                    "verdict": "continue",
                    "rationale": "No lookup.",
                    "findings": [{
                        "description": "Audience is clear.",
                        "owner": "pm",
                        "user_actionable": True,
                        "decision_impact": "Who.",
                        "evidence_ids": [context["current_message"]["id"]],
                        "item_ids": [],
                        "suggested_mode": "clarify",
                        "public_lookup": False,
                    }],
                })
            if "Follow the review" in prompt:
                return '{"mode":"ask","reply":"Next.","question":"Q?","target":null}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=Mock(return_value=()))
        session = PilotSession(graph, io.StringIO())
        offer = session.apply({"action": "message", "text": "first"})["lookup_offer"]
        self.assertIsNotNone(offer)
        self.assertTrue(pending_interrupts(graph.graph, session.id))
        session.apply({"action": "message", "text": "changed my mind"})
        self.assertEqual(pending_interrupts(graph.graph, session.id), ())
        self.assertIsNone(session.lookup_offer)
        with self.assertRaisesRegex(ValueError, "邀請已失效"):
            session.apply({"action": "lookup", "lookup_offer": offer})


if __name__ == "__main__":
    unittest.main()
