import os
import unittest
from unittest.mock import patch

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from discovery.checkpointing import abandon_pending_thread, pending_interrupts
from discovery.llm import build_model_br, build_web_graph
from discovery.state import ModelAttempt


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


if __name__ == "__main__":
    unittest.main()
