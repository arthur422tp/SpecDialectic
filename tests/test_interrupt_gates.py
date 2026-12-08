import unittest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from discovery.checkpointing import abandon_pending_thread, pending_interrupts
from discovery.llm import build_model_br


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

    def test_build_model_br_defaults_to_checkpointer(self):
        graph = build_model_br(lambda prompt, raw: '{"operations":[]}', lookup=lambda: ())
        self.assertIsNotNone(graph._checkpointer)


if __name__ == "__main__":
    unittest.main()
