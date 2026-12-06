import json
import unittest

from discovery.llm import build_model_br


class RecordingRepairTests(unittest.TestCase):
    def run_case(self, *, invalid=False):
        repairs = []

        def model(prompt, raw):
            context = json.loads(raw)
            message = context["current_message"]
            if "Repair only open questions" in prompt:
                repairs.append(message["id"])
                item = context["preview"][0]
                return json.dumps({"operations": [{
                    "op": "revise_item", "op_id": "repair",
                    "item_id": "unrelated" if invalid else item["id"],
                    "reason": "Record the requester answer",
                    "changes": {
                        "category": "context", "content": "Show daily charts.",
                        "evidence_ids": [message["id"]],
                        "verification": "not_applicable", "verification_owner": None,
                    },
                }]})
            if "Independently evaluate" in prompt:
                if message["text"] == "Daily charts.":
                    return json.dumps({"verdict": "converged", "rationale": "Answered.", "findings": [{
                        "description": "Chart period is answered but still open.", "owner": "pm",
                        "user_actionable": False, "decision_impact": "Draft is stale.",
                        "evidence_ids": [message["id"]], "item_ids": [context["preview"][0]["id"]],
                        "suggested_mode": None, "recording_gap": True,
                    }]})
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

        graph = build_model_br(model)
        initial = graph.turn("chart", "I need a chart.")
        result = graph.turn("chart", "Daily charts.")
        self.assertEqual(len(repairs), 1)
        self.assertEqual(result.snapshot.items[0].id, initial.snapshot.items[0].id)
        return result

    def test_repair_revises_same_item_and_preserves_attempt_cap(self):
        result = self.run_case()
        self.assertEqual(result.snapshot.items[0].category, "context")
        self.assertEqual(result.snapshot.status, "awaiting_confirmation")
        self.assertEqual([a.stage for a in result.model_attempts],
                         ["extract", "review", "repair", "plan"])

    def test_unrelated_repair_target_cannot_change_draft_or_offer_confirmation(self):
        result = self.run_case(invalid=True)
        self.assertEqual(result.snapshot.items[0].category, "open_question")
        self.assertEqual(result.snapshot.status, "paused")
        self.assertIsNone(result.snapshot.recommendation)
        self.assertIn("不需要重答", result.response)
