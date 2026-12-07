import unittest

from langgraph.checkpoint.memory import InMemorySaver

from discovery.graph import build_br
from discovery.state import Action, Review


class GraphCheckpointTests(unittest.TestCase):
    def test_prior_error_does_not_force_fallback_next_turn(self):
        calls = {"extract": 0}

        def extract(state):
            calls["extract"] += 1
            if calls["extract"] == 1:
                raise ValueError("boom")
            return {"operations": []}

        def review(state):
            return Review("continue", "ok")

        def plan(state):
            return Action("ok")

        saver = InMemorySaver()
        graph = build_br(extract=extract, review=review, plan=plan, checkpointer=saver)
        graph.turn("s1", "first")
        outcome = graph.turn("s1", "second")
        self.assertIsNone(outcome.error)
        self.assertGreaterEqual(calls["extract"], 2)

    def test_merge_model_attempts_dedupes_by_id(self):
        from discovery.state import ModelAttempt, merge_model_attempts
        a = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
        b = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
        c = ModelAttempt(id="2", stage="review", elapsed_seconds=0.2)
        self.assertEqual([x.id for x in merge_model_attempts([a], [b, c])], ["1", "2"])


if __name__ == "__main__":
    unittest.main()
