import io
import json
import tempfile
import unittest
from pathlib import Path

from discovery.graph import build_br
from discovery.runner import run_session
from discovery.state import Action, Review


class SessionRunnerTests(unittest.TestCase):
    def test_multiturn_controls_trace_and_export(self):
        def extract(state):
            if state["base"].items:
                return {"operations": []}
            evidence = [state["user_message"].id]
            return {"operations": [
                {"op": "add_item", "op_id": "decision", "item": {
                    "category": "decision", "content": "Use a daily report",
                    "source": "human", "evidence_ids": evidence, "stance": "adopted",
                    "stance_evidence_ids": evidence, "decision_reason": "The meeting is daily",
                    "decision_reason_evidence_ids": evidence,
                }},
                {"op": "add_item", "op_id": "access", "item": {
                    "category": "open_question", "content": "Check orders source access",
                    "source": "ai", "evidence_ids": evidence,
                    "verification": "unverified", "verification_owner": "rd",
                }},
                {"op": "bad", "op_id": "rejected"},
            ]}

        graph = build_br(
            extract=extract,
            review=lambda _: Review("converged", "RD can verify access"),
            plan=lambda _: Action("Daily report. RD will check access."),
        )
        with tempfile.TemporaryDirectory() as directory:
            paused = Path(directory) / "paused draft.md"
            completed = Path(directory) / "confirmed.md"
            output = io.StringIO()
            trace = io.StringIO()
            run_session(
                graph, "br", "test", trace,
                input_stream=io.StringIO(
                    "Use a daily report because the meeting is daily.\n"
                    f"/pause\n/export {paused}\n/confirm\n/resume\n"
                    f"Access remains unknown.\n/confirm\n/export {completed}\n/quit\n"
                ),
                output=output,
            )
            records = [json.loads(line) for line in trace.getvalue().splitlines()]
            self.assertEqual([row["event"] for row in records],
                             ["turn", "pause", "export", "confirm", "resume",
                              "turn", "confirm", "export", "quit"])
            self.assertEqual(records[0]["rejected_operations"][0]["reason"], "invalid_operation")
            self.assertEqual(records[0]["status"], "awaiting_confirmation")
            self.assertEqual(records[3]["error"], "no_current_recommendation")
            self.assertEqual(records[6]["status"], "completed")
            self.assertEqual(records[6]["control"]["reviewed_turn_id"], records[5]["turn_id"])
            self.assertIn("Paused", paused.read_text())
            document = completed.read_text()
            self.assertIn("The meeting is daily", document)
            self.assertIn("Check orders source access", document)
            self.assertIn("RD", document)
            self.assertIn("Confirmed by requester", document)
            self.assertIn(records[0]["messages"][0]["id"], document)
