import json
import unittest

from langgraph.checkpoint.memory import InMemorySaver

from discovery.graph import build_br
from discovery.llm import build_model_br
from discovery.state import Action, ModelAttempt, Review, merge_model_attempts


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
        a = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
        b = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
        c = ModelAttempt(id="2", stage="review", elapsed_seconds=0.2)
        self.assertEqual([x.id for x in merge_model_attempts([a], [b, c])], ["1", "2"])

    def test_merge_model_attempts_empty_right_keeps_left(self):
        left = [ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)]
        self.assertEqual([x.id for x in merge_model_attempts(left, [])], ["1"])

    def test_inmemory_saver_bounds_attempts_across_turns(self):
        def model(instruction, context):
            payload = json.loads(context)
            message_id = payload["current_message"]["id"]
            if "Independently evaluate" in instruction:
                return json.dumps({
                    "verdict": "continue",
                    "rationale": "The audience is open.",
                    "findings": [{
                        "description": "Audience is unknown.",
                        "owner": "pm",
                        "user_actionable": True,
                        "decision_impact": "Choose the audience.",
                        "evidence_ids": [message_id],
                        "item_ids": [],
                        "suggested_mode": "clarify",
                    }],
                })
            if "Follow the review" in instruction:
                return json.dumps({
                    "mode": "clarify",
                    "reply": "Who reviews the report?",
                    "question": "Who reviews the report?",
                })
            return json.dumps({"operations": []})

        graph = build_model_br(model, checkpointer=InMemorySaver())
        lengths = []
        for index in range(4):
            outcome = graph.turn("same-thread", f"Turn {index} still needs an audience")
            self.assertIsNone(outcome.error)
            self.assertLessEqual(len(outcome.model_attempts), 4)
            self.assertEqual([attempt.stage for attempt in outcome.model_attempts], ["extract", "review", "plan"])
            lengths.append(len(outcome.model_attempts))
        self.assertEqual(lengths, [3, 3, 3, 3])


if __name__ == "__main__":
    unittest.main()
