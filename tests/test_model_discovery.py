import json
import unittest
from unittest.mock import patch

from discovery.llm import ChatCompletionsModel, build_model_b, build_model_br


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.contexts = []

    def __call__(self, instruction, context):
        self.contexts.append(json.loads(context))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        if callable(response):
            response = response(self.contexts[-1])
        return json.dumps(response)


def extract(context):
    return {"operations": [
        {"op": "add_item", "op_id": "goal", "item": {
            "category": "objective", "content": "Track daily orders", "source": "human",
            "evidence_ids": [context["current_message"]["id"]],
        }},
        {"op": "unsupported", "op_id": "bad"},
    ]}


class ModelDiscoveryTests(unittest.TestCase):
    def test_pending_verification_preserves_request_and_owner(self):
        def model(instruction, context):
            context = json.loads(context)
            if "Independently evaluate" in instruction:
                return '{"verdict":"blocked","summary":"RD must verify access."}'
            evidence = [context["current_message"]["id"]]
            self.assertIn("verification_evidence_ids must be empty for unverified", instruction)
            return json.dumps({"operations": [
                {"op": "add_item", "op_id": "pending", "item": {
                    "category": "open_question", "source": "human",
                    "content": "Can RD access order data?", "evidence_ids": evidence,
                    "verification": "unverified", "verification_owner": "rd",
                }},
                {"op": "add_item", "op_id": "invalid", "item": {
                    "category": "open_question", "source": "human",
                    "content": "Can RD access customer data?", "evidence_ids": evidence,
                    "verification": "unverified", "verification_owner": "rd",
                    "verification_evidence_ids": evidence,
                }},
            ]})

        result = build_model_br(model).turn("demo", "RD still needs to verify order data access.")
        self.assertEqual([op.reason for op in result.rejected_operations], ["invalid_status"])
        (item,) = result.snapshot.items
        self.assertEqual((item.verification, item.verification_owner), ("unverified", "rd"))
        self.assertEqual(item.evidence_ids, (result.snapshot.messages[0].id,))
        self.assertEqual(item.verification_evidence_ids, ())

    def test_b_direct_proposal_keeps_valid_operation(self):
        def proposal(context):
            return {"patch": extract(context), "action": {
                "reply": "Who uses the report?", "question": "Who uses the report?",
                "target": {"kind": "add_op", "id": "goal"},
            }}

        model = ScriptedModel(proposal)
        result = build_model_b(model).turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts], ["propose"])
        self.assertEqual(result.rejected_operations[0].op_id, "bad")
        self.assertEqual(result.snapshot.question_events[0].target_item_id,
                         result.snapshot.items[0].id)

    def test_br_reviews_validated_preview_and_requires_confirmation(self):
        model = ScriptedModel(
            extract, {"verdict": "converged", "summary": "RD owns the unknown."},
            {"reply": "Track daily orders. RD will check the source."},
        )
        graph = build_model_br(model)
        result = graph.turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts], ["extract", "review", "plan"])
        self.assertEqual(model.contexts[1]["preview"][0]["content"], "Track daily orders")
        self.assertEqual(len(model.contexts[1]["preview"]), 1)
        self.assertEqual(model.contexts[2]["review"]["verdict"], "converged")
        self.assertEqual(result.snapshot.status, "awaiting_confirmation")
        self.assertEqual(graph.confirm("demo", result.snapshot.recommendation).status, "completed")

    def test_br_four_attempt_cap_keeps_preview_on_planner_failure(self):
        model = ScriptedModel(
            TimeoutError(), extract, {"verdict": "converged", "summary": "Ready for review."},
            {"reply": "Who uses it?", "question": "Who uses it?"},
        )
        result = build_model_br(model).turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts],
                         ["extract", "extract", "review", "plan"])
        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertEqual(result.snapshot.status, "paused")
        self.assertIsNone(result.snapshot.recommendation)
        self.assertEqual(len(result.snapshot.items), 1)

    def test_control_uses_no_model_and_retry_budget_resets_per_turn(self):
        model = ScriptedModel(
            {}, {"operations": []}, {"verdict": "blocked", "summary": "RD must verify access."},
            {}, {"operations": []}, {"verdict": "blocked", "summary": "Access remains unknown."},
        )
        graph = build_model_br(model)
        self.assertEqual(graph.turn("demo", command="pause").model_attempts, ())
        for message in ("Need a report", "Access is still unresolved"):
            result = graph.turn("demo", message)
            self.assertEqual([a.stage for a in result.model_attempts], ["extract", "extract", "review"])
            self.assertEqual(result.snapshot.status, "paused")

    def test_failed_review_keeps_preview_and_skips_planner(self):
        model = ScriptedModel(extract, {"verdict": "approved"}, TimeoutError())
        result = build_model_br(model).turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts], ["extract", "review", "review"])
        self.assertEqual(len(result.snapshot.items), 1)
        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertIsNone(result.snapshot.recommendation)


class ChatCompletionsTests(unittest.TestCase):
    @patch("discovery.llm.http.client.HTTPSConnection")
    def test_endpoint_sends_json_mode_request_and_returns_content(self, connect):
        connection = connect.return_value
        response = connection.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{
                "finish_reason": "stop", "message": {"content": '{"operations":[]}'},
            }],
            "usage": {"prompt_tokens": 11, "completion_tokens": 5},
        }).encode()
        model = ChatCompletionsModel(
            "https://example.test/v1/chat/completions?version=1", "test-model",
            api_key="test-key", timeout=2,
        )
        completion = model.complete("Return JSON", "{}")
        self.assertEqual(completion.text, '{"operations":[]}')
        self.assertEqual((completion.input_tokens, completion.output_tokens), (11, 5))
        connect.assert_called_once_with("example.test", None, timeout=2)
        method, path, body, headers = connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions?version=1"))
        self.assertEqual(headers["Authorization"], "Bearer test-key")
        self.assertEqual(json.loads(body), {
            "model": "test-model",
            "messages": [
                {"role": "system", "content": "Return JSON"},
                {"role": "user", "content": "{}"},
            ],
            "response_format": {"type": "json_object"},
        })
        connection.close.assert_called_once()
