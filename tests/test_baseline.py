import json
import unittest

from discovery.llm import build_model_a


class BaselineTests(unittest.TestCase):
    def test_failed_reply_attempts_record_safe_specific_validation_reason(self):
        secret_text = "untrusted provider field should not appear in diagnostics"
        responses = iter((
            '{"reply":"Here is the draft.","question":"What else?"}',
            json.dumps({"reply": "Here is the draft.", secret_text: "extra"}),
        ))
        graph = build_model_a(lambda *_: next(responses))
        outcome = graph.turn("demo", "Draft a report.")
        self.assertEqual(outcome.snapshot.status, "paused")
        self.assertEqual(
            [attempt.error_detail for attempt in outcome.model_attempts],
            ["question_missing_from_reply", "schema:extra_forbidden"],
        )
        self.assertNotIn(secret_text, repr(outcome.model_attempts))

    def test_a_receives_only_visible_conversation_and_skips_model_on_stop(self):
        contexts = []

        def model(instruction, context):
            self.assertNotIn("op_id", instruction)
            contexts.append(json.loads(context))
            return '{"reply":"Who uses the report?","question":"Who uses the report?"}'

        graph = build_model_a(model)
        result = graph.turn("first", "Track daily orders")
        graph.turn("first", "The operations team")
        stopped = graph.turn("first", "Stop asking")
        graph.turn("second", "Review delivery delays")
        self.assertEqual(contexts, [
            [{"role": "user", "content": "Track daily orders"}],
            [
                {"role": "user", "content": "Track daily orders"},
                {"role": "assistant", "content": "Who uses the report?"},
                {"role": "user", "content": "The operations team"},
            ],
            [{"role": "user", "content": "Review delivery delays"}],
        ])
        self.assertEqual(result.snapshot.items, ())
        self.assertEqual(result.snapshot.question_events[0].text, "Who uses the report?")
        self.assertEqual(len(result.model_attempts), 1)
        self.assertEqual(stopped.model_attempts, ())
