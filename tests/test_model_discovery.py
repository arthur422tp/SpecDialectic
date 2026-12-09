import json
import unittest
from unittest.mock import patch

from discovery.domain import RequirementPatch
from discovery.export import render_draft
from discovery.llm import (
    ChatCompletionsModel,
    ModelResponse,
    ModelResponseError,
    build_model_b,
    build_model_br,
)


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
    def test_patch_schema_describes_stance_conditions_explicitly(self):
        fields = RequirementPatch.model_json_schema()["$defs"]["NewItemFields"]
        rule, evidence_rule = fields["allOf"]
        self.assertEqual(set(rule["if"]["properties"]["category"]["enum"]),
                         {"requirement", "constraint", "decision"})
        self.assertEqual(rule["then"]["required"], ["stance"])
        self.assertNotIn("not_applicable", rule["then"]["properties"]["stance"]["enum"])
        self.assertEqual(rule["else"]["properties"]["stance"]["const"], "not_applicable")
        self.assertEqual(set(evidence_rule["if"]["properties"]["stance"]["enum"]),
                         {"adopted", "rejected"})
        self.assertEqual(evidence_rule["then"]["required"], ["stance_evidence_ids"])
        self.assertEqual(evidence_rule["else"]["properties"]["stance_evidence_ids"]["maxItems"], 0)
    def test_reviewer_retries_truncation_with_usage_and_shorter_output_instruction(self):
        scripted = ScriptedModel(
            {"operations": []},
            ModelResponseError("provider_output_limit", usage=ModelResponse("", 200, 2048)),
            {"verdict": "converged", "rationale": "No further choice is needed.", "findings": []},
            {"mode": "summarize", "reply": "The scope is settled."},
        )
        prompts = []

        def model(instruction, context):
            prompts.append(instruction)
            return scripted(instruction, context)

        result = build_model_br(model).turn("demo", "We agreed on the scope.")
        first_review = result.model_attempts[1]
        self.assertEqual((first_review.input_tokens, first_review.output_tokens), (200, 2048))
        self.assertEqual(first_review.error_detail, "provider_output_limit")
        self.assertIn("only the most consequential finding", prompts[2])
        self.assertEqual(len(result.model_attempts), 4)
        self.assertEqual(result.snapshot.status, "awaiting_confirmation")

    def test_pending_verification_preserves_request_and_owner(self):
        def model(instruction, context):
            context = json.loads(context)
            if "Independently evaluate" in instruction:
                return '{"verdict":"blocked","rationale":"RD must verify access.","findings":[]}'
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
        self.assertEqual(result.rejected_operations[0].detail, "verification_evidence_mismatch")
        (item,) = result.snapshot.items
        self.assertEqual((item.verification, item.verification_owner), ("unverified", "rd"))
        self.assertEqual(item.evidence_ids, (result.snapshot.messages[0].id,))
        self.assertEqual(item.verification_evidence_ids, ())

    def test_direct_proposal_prompt_explains_category_and_stance_binding(self):
        def model(instruction, context):
            self.assertIn("requirement, constraint, and decision items need a stance", instruction)
            message_id = json.loads(context)["current_message"]["id"]
            return json.dumps({
                "patch": {"operations": [{
                    "op": "add_item", "op_id": "goal", "item": {
                        "category": "requirement", "stance": "adopted",
                        "content": "Show the daily order count", "source": "human",
                        "evidence_ids": [message_id], "stance_evidence_ids": [message_id],
                    },
                }]},
                "action": {"mode": "answer", "reply": "The report will show the daily order count."},
            })

        result = build_model_b(model).turn("demo", "We agreed to show the daily order count.")
        self.assertEqual(result.rejected_operations, ())
        self.assertEqual(result.snapshot.items[0].stance, "adopted")

    def test_b_direct_proposal_keeps_valid_operation(self):
        def proposal(context):
            return {"patch": extract(context), "action": {
                "mode": "clarify",
                "reply": "Who uses the report?", "question": "Who uses the report?",
                "target": {"kind": "add_op", "id": "goal"},
            }}

        model = ScriptedModel(proposal)
        result = build_model_b(model).turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts], ["propose"])
        self.assertEqual(result.rejected_operations[0].op_id, "bad")
        self.assertEqual(result.snapshot.question_events[0].target_item_id,
                         result.snapshot.items[0].id)
        self.assertEqual(result.action.mode, "clarify")
        self.assertEqual(result.action.target.id, result.snapshot.items[0].id)

    def test_b_keeps_valid_patch_when_question_metadata_is_absent_from_reply(self):
        def proposal(context):
            return {"patch": extract(context), "action": {
                "mode": "clarify", "reply": "Who reviews those numbers?",
                "question": "Who is the audience?", "target": {"kind": "add_op", "id": "goal"},
            }}

        result = build_model_b(ScriptedModel(proposal)).turn("demo", "Track daily orders")
        self.assertIsNone(result.error)
        self.assertEqual(len(result.model_attempts), 1)
        self.assertEqual(result.snapshot.revision, 1)
        self.assertEqual(result.snapshot.items[0].content, "Track daily orders")
        self.assertEqual(result.rejected_operations[0].op_id, "bad")
        self.assertEqual(result.snapshot.question_events, ())
        self.assertEqual(result.action_warning, "question_missing_from_reply")
        self.assertIsNone(result.action.target)
        self.assertIn("Who reviews those numbers?", result.response)

    def test_b_records_question_verbatim_when_only_whitespace_differs(self):
        model = ScriptedModel({
            "patch": {"operations": []},
            "action": {"mode": "clarify", "reply": "Who reviews\nthe report?",
                       "question": "Who reviews the report?"},
        })
        result = build_model_b(model).turn("demo", "Track daily orders")
        self.assertEqual(result.snapshot.questions, ("Who reviews\nthe report?",))
        self.assertIsNone(result.action_warning)

    def test_br_reviews_validated_preview_and_requires_confirmation(self):
        model = ScriptedModel(
            extract, {"verdict": "converged", "rationale": "RD owns the unknown.", "findings": []},
            {"mode": "summarize", "reply": "Track daily orders. RD will check the source."},
        )
        graph = build_model_br(model)
        result = graph.turn("demo", "Track daily orders")
        self.assertEqual([a.stage for a in result.model_attempts], ["extract", "review", "plan"])
        self.assertEqual(model.contexts[1]["preview"][0]["content"], "Track daily orders")
        self.assertEqual(len(model.contexts[1]["preview"]), 1)
        self.assertEqual(model.contexts[2]["review"]["verdict"], "converged")
        self.assertEqual(result.snapshot.status, "awaiting_confirmation")
        self.assertEqual(graph.confirm("demo", result.snapshot.recommendation).status, "completed")

    def test_reviewer_cannot_converge_with_an_actionable_permission_gap(self):
        def contradictory_review(context):
            return {
                "verdict": "converged", "rationale": "The viewing role is clear.",
                "findings": [{
                    "description": "Who can make bookings is still open.", "owner": "pm",
                    "user_actionable": True, "decision_impact": "Changes booking permissions.",
                    "evidence_ids": [context["current_message"]["id"]], "item_ids": [],
                    "suggested_mode": "clarify",
                }],
            }

        model = ScriptedModel(
            {"operations": []}, contradictory_review,
            lambda context: (
                {"mode": "summarize", "reply": "Ready for confirmation."}
                if "review" in context else contradictory_review(context)
            ),
        )
        result = build_model_br(model).turn("booking", "Company staff can view free rooms.")
        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertIsNone(result.snapshot.recommendation)
        self.assertEqual(result.model_attempts[-1].error_detail, "converged_with_actionable_finding")

    def test_br_four_attempt_cap_keeps_preview_on_planner_failure(self):
        model = ScriptedModel(
            TimeoutError(), extract, {"verdict": "converged", "rationale": "Ready for review.", "findings": []},
            {"mode": "summarize", "reply": "Who uses it?", "question": "Who uses it?"},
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
            {}, {"operations": []}, {"verdict": "blocked", "rationale": "RD must verify access.", "findings": []},
            {}, {"operations": []}, {"verdict": "blocked", "rationale": "Access remains unknown.", "findings": []},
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

    def test_br_rejects_unknown_finding_reference_and_recovers_on_retry(self):
        def review(context, valid=False):
            return {
                "verdict": "continue", "rationale": "The audience affects scope.",
                "findings": [{
                    "description": "The report audience is unknown.", "owner": "pm",
                    "user_actionable": True, "decision_impact": "Who needs the report.",
                    "evidence_ids": [context["current_message"]["id"] if valid else "another-session"],
                    "item_ids": [context["preview"][0]["id"]], "suggested_mode": "clarify",
                }],
            }

        model = ScriptedModel(
            extract, review, lambda state: review(state, valid=True),
            {"mode": "clarify", "reply": "Who uses the report?", "question": "Who uses the report?"},
        )
        result = build_model_br(model).turn("demo", "Track daily orders")
        self.assertEqual(result.model_attempts[1].error_detail, "unknown_finding_evidence")
        self.assertEqual(len(result.model_attempts), 4)
        self.assertTrue(result.review.findings[0].user_actionable)
        self.assertEqual(model.contexts[-1]["review"]["findings"][0]["owner"], "pm")
        self.assertEqual(result.action.mode, "clarify")
        self.assertEqual(len(result.snapshot.question_events), 1)

    def test_br_cannot_ask_again_when_only_draft_entry_is_missing(self):
        def review(context):
            return {
                "verdict": "converged", "rationale": "The requester already stated the goal.",
                "findings": [{
                    "description": "The draft omitted the daily order count goal.", "owner": "unknown",
                    "user_actionable": False, "decision_impact": "The draft should preserve the goal.",
                    "evidence_ids": [context["current_message"]["id"]],
                    "item_ids": [], "suggested_mode": "summarize",
                }],
            }

        model = ScriptedModel(
            {"operations": []}, review,
            {"mode": "summarize", "reply": "Do you want daily order counts?", "question": "Do you want daily order counts?"},
            {"mode": "summarize", "reply": "You already chose daily order counts. RD should verify access."},
        )
        result = build_model_br(model).turn("demo", "We chose daily order counts. RD will verify access.")
        self.assertEqual(result.model_attempts[2].error_detail, "question_in_convergence_summary")
        self.assertTrue(result.review.findings)
        self.assertEqual(result.snapshot.question_events, ())
        self.assertEqual(result.action.mode, "summarize")

    def test_br_rejects_continue_without_actionable_finding(self):
        review = {"verdict": "continue", "rationale": "The draft has a blank field.", "findings": []}
        model = ScriptedModel(
            {"operations": []},
            review, review,
        )
        result = build_model_br(model).turn("demo", "I have settled the scope.")
        self.assertEqual(result.model_attempts[-1].error_detail, "continue_without_actionable_finding")
        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertIsNone(result.snapshot.recommendation)

    def test_br_does_not_ask_about_a_nonactionable_item_when_another_item_is_actionable(self):
        def review(context):
            evidence = [context["current_message"]["id"]]
            known, undecided = context["preview"]
            return {
                "verdict": "continue", "rationale": "The delivery method is still open.",
                "findings": [
                    {"description": "The goal is already known.", "owner": "unknown",
                     "user_actionable": False, "decision_impact": "No requester decision.",
                     "evidence_ids": evidence, "item_ids": [known["id"]], "suggested_mode": None},
                    {"description": "Delivery is still open.", "owner": "pm",
                     "user_actionable": True, "decision_impact": "Choose delivery.",
                     "evidence_ids": evidence, "item_ids": [undecided["id"]], "suggested_mode": "compare"},
                ],
            }

        def plan(index, question):
            return lambda context: {
                "mode": "clarify", "reply": question, "question": question,
                "target": {"kind": "item", "id": context["preview"][index]["id"]},
            }

        def patch_with_open_question(context):
            return {"operations": [extract(context)["operations"][0], {
                "op": "add_item", "op_id": "delivery", "item": {
                    "category": "open_question", "content": "How to deliver the report?",
                    "source": "human", "evidence_ids": [context["current_message"]["id"]],
                },
            }]}

        model = ScriptedModel(
            patch_with_open_question, review,
            plan(0, "Do you want daily order counts?"), plan(1, "How will you use the report?"),
        )
        result = build_model_br(model).turn("demo", "We need daily order counts but haven't chosen how to get them.")
        self.assertEqual(result.model_attempts[2].error_detail, "question_without_actionable_finding")
        self.assertEqual(len(result.model_attempts), 4)
        self.assertEqual(result.snapshot.questions, ("How will you use the report?",))
        self.assertEqual(result.action.target.id, result.snapshot.items[1].id)

    def test_stop_mode_pauses_without_a_question_or_completion(self):
        model = ScriptedModel(
            {"patch": {"operations": []}, "action": {"mode": "stop", "reply": "We can stop here."}},
        )
        result = build_model_b(model).turn("demo", "That is all the context for now.")
        self.assertEqual(result.action.mode, "stop")
        self.assertEqual(result.snapshot.status, "paused")
        self.assertEqual(result.snapshot.question_events, ())
        self.assertIsNone(result.snapshot.recommendation)

    def test_br_normalizes_question_whitespace_before_review_guard(self):
        def review(context):
            return {"verdict": "continue", "rationale": "The audience is open.", "findings": [{
                "description": "Audience is unknown.", "owner": "pm", "user_actionable": True,
                "decision_impact": "Choose the audience.", "evidence_ids": [context["current_message"]["id"]],
                "item_ids": [], "suggested_mode": "clarify",
            }]}
        model = ScriptedModel({"operations": []}, review, {
            "mode": "clarify", "reply": "Who reviews\nthe report?", "question": "Who reviews the report?",
        })
        result = build_model_br(model).turn("demo", "Track orders.")
        self.assertEqual(len(result.model_attempts), 3)
        self.assertEqual(result.snapshot.questions, ("Who reviews\nthe report?",))

    def test_br_mismatched_question_keeps_draft_and_validated_review_in_trace(self):
        def review(context):
            return {"verdict": "continue", "rationale": "The audience is open.", "findings": [{
                "description": "Audience is unknown.", "owner": "pm", "user_actionable": True,
                "decision_impact": "Choose the audience.", "evidence_ids": [context["current_message"]["id"]],
                "item_ids": [], "suggested_mode": "clarify",
            }]}
        plan = {"mode": "clarify", "reply": "Does it export CSV?", "question": "Who needs this?"}
        result = build_model_br(ScriptedModel(extract, review, plan, plan)).turn("demo", "Track orders.")
        self.assertEqual(len(result.snapshot.items), 1)
        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertEqual(result.review_before_plan_failure.verdict, "continue")
        self.assertEqual(result.snapshot.questions, ())
        self.assertNotIn("Does it export CSV?", result.response)
        self.assertIsNone(result.snapshot.recommendation)

    def test_br_preserves_named_verification_owner(self):
        def patch(context):
            return {"operations": [{"op": "add_item", "op_id": "check", "item": {
                "category": "open_question", "content": "Verify staffing capacity.",
                "source": "human", "evidence_ids": [context["current_message"]["id"]],
                "verification": "unverified", "verification_owner": "external",
                "verification_owner_label": "pickup lead",
            }}]}
        model = ScriptedModel(patch, {"verdict": "converged", "rationale": "Next owner is known.", "findings": []},
                              {"mode": "summarize", "reply": "The pickup lead will check capacity."})
        result = build_model_br(model).turn("demo", "The pickup lead will verify staffing capacity.")
        (item,) = result.snapshot.items
        self.assertEqual((item.verification_owner, item.verification_owner_label), ("external", "pickup lead"))
        self.assertEqual(item.verification, "unverified")
        self.assertIn("Owner: pickup lead.", render_draft(result.snapshot))
        self.assertIn(
            "Verification: Unverified. Owner: pickup lead.",
            result.response.split("Saved draft", 1)[1],
        )


class ChatCompletionsTests(unittest.TestCase):
    @patch("discovery.llm.http.client.HTTPSConnection")
    def test_truncated_response_retains_usage_without_exposing_partial_text(self, connect):
        response = connect.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{"finish_reason": "length", "message": {"content": "partial private reply"}}],
            "usage": {"prompt_tokens": 180, "completion_tokens": 2048},
        }).encode()
        model = ChatCompletionsModel("https://example.test/v1/chat/completions", "test-model")
        with self.assertRaisesRegex(ModelResponseError, "provider_output_limit") as caught:
            model.complete("Return JSON", "{}")
        usage = caught.exception.usage
        self.assertEqual((usage.input_tokens, usage.output_tokens), (180, 2048))
        self.assertEqual(usage.text, "")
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

    @patch("discovery.llm.http.client.HTTPSConnection")
    def test_on_delta_receives_reply_text_not_json(self, connect):
        response = connect.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": '{"mode":"answer","reply":"Hello","question":null}'},
            }],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        }).encode()
        model = ChatCompletionsModel("https://example.test/v1/chat/completions", "test-model")
        deltas = []
        completion = model.complete("Return JSON", "{}", on_delta=deltas.append)
        self.assertEqual(deltas, ["Hello"])
        self.assertIn('"mode"', completion.text)

        response.read.return_value = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"content": '{"operations":[]}'}}],
            "usage": {},
        }).encode()
        extract_deltas = []
        model.complete("Return JSON", "{}", on_delta=extract_deltas.append)
        self.assertEqual(extract_deltas, [])
