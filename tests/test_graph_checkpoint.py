import json
import threading
import unittest

from langgraph.checkpoint.memory import InMemorySaver

from discovery.graph import build_br
from discovery.llm import build_model_b, build_model_br
from discovery.state import Action, ModelAttempt, Review, merge_model_attempts


class GraphCheckpointTests(unittest.TestCase):
    def test_concurrent_model_runs_keep_their_own_attempts(self):
        second_started = threading.Event()
        first_finished = threading.Event()
        first_calls = 0

        def model(_instruction, context):
            nonlocal first_calls
            text = json.loads(context)["current_message"]["text"]
            if text == "first":
                first_calls += 1
                if first_calls == 1:
                    self.assertTrue(second_started.wait(1))
                    raise ValueError("retry first")
                return '{"patch":{"operations":[]},"action":{"mode":"answer","reply":"first"}}'
            second_started.set()
            self.assertTrue(first_finished.wait(1))
            return '{"patch":{"operations":[]},"action":{"mode":"answer","reply":"second"}}'

        graph = build_model_b(model)
        outcomes = {}

        def run(session_id):
            outcomes[session_id] = graph.turn(session_id, session_id)
            if session_id == "first":
                first_finished.set()

        first = threading.Thread(target=run, args=("first",))
        second = threading.Thread(target=run, args=("second",))
        first.start()
        second.start()
        first.join(2)
        second.join(2)

        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(len(outcomes["first"].model_attempts), 2)
        self.assertEqual(len(outcomes["second"].model_attempts), 1)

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

    def test_review_graph_moves_review_and_repair_off_parent(self):
        from discovery.graph import build_review_graph

        def review(state):
            return Review("continue", "ok")

        graph = build_br(
            extract=lambda state: {"operations": []},
            review=review,
            plan=lambda state: Action("ok"),
            repair=lambda state: {"operations": []},
            lookup=lambda: (),
        )
        parent = set(graph.graph.get_graph().nodes)
        self.assertIn("run_review_graph", parent)
        self.assertIn("lookup_gate", parent)
        self.assertNotIn("offer_public_lookup", parent)
        self.assertIn("lookup_public_information", parent)
        self.assertNotIn("review_discovery", parent)
        self.assertNotIn("repair_recording_gaps", parent)

        child = set(build_review_graph(
            review=review, repair=lambda state: {"operations": []},
        ).get_graph().nodes)
        self.assertIn("review_discovery", child)
        self.assertIn("repair_recording_gaps", child)
        self.assertNotIn("lookup_gate", child)
        self.assertNotIn("offer_public_lookup", child)
        self.assertNotIn("lookup_public_information", child)

    def test_review_subgraph_does_not_double_count_repair_attempts(self):
        def model(prompt, raw):
            context = json.loads(raw)
            message = context["current_message"]
            if "Repair only open questions" in prompt:
                item = context["preview"][0]
                return json.dumps({"operations": [{
                    "op": "revise_item", "op_id": "repair", "item_id": item["id"],
                    "reason": "Record the requester answer",
                    "changes": {
                        "category": "context", "content": "Show daily charts.",
                        "evidence_ids": [message["id"]],
                        "verification": "not_applicable", "verification_owner": None,
                    },
                }]})
            if "Independently evaluate" in prompt:
                if message["text"] == "Daily charts.":
                    return json.dumps({
                        "verdict": "converged", "rationale": "Answered.",
                        "findings": [{
                            "description": "Chart period is answered but still open.",
                            "owner": "pm", "user_actionable": False,
                            "decision_impact": "Draft is stale.",
                            "evidence_ids": [message["id"]],
                            "item_ids": [context["preview"][0]["id"]],
                            "suggested_mode": None, "recording_gap": True,
                        }],
                    })
                return '{"verdict":"converged","rationale":"Initial draft.","findings":[]}'
            if "Follow the review" in prompt:
                return '{"mode":"summarize","reply":"Draft ready."}'
            if message["text"] == "Daily charts.":
                return '{"operations":[]}'
            return json.dumps({"operations": [{
                "op": "add_item", "op_id": "question",
                "item": {
                    "category": "open_question", "content": "Which chart period?",
                    "source": "human", "evidence_ids": [message["id"]],
                    "verification": "unverified", "verification_owner": "pm",
                },
            }]})

        graph = build_model_br(model, checkpointer=InMemorySaver())
        graph.turn("chart", "I need a chart.")
        outcome = graph.turn("chart", "Daily charts.")
        ids = [attempt.id for attempt in outcome.model_attempts]
        self.assertEqual(
            [attempt.stage for attempt in outcome.model_attempts],
            ["extract", "review", "repair", "plan"],
        )
        self.assertLessEqual(len(outcome.model_attempts), 4)
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
