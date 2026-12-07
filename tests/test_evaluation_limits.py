import unittest
from decimal import Decimal

from discovery.evaluation import (
    BudgetExceeded,
    LunaBudget,
    SessionBudget,
    SessionLimits,
)
from discovery.llm import ModelResponse


class EvaluationLimitsTests(unittest.TestCase):
    def test_role_price_and_missing_usage_reserve_before_call(self):
        calls = []
        budget = LunaBudget(lambda *args: calls.append(args) or "no usage", Decimal("1"),
                            input_limit=30, input_rate=Decimal(".01"),
                            output_rate=Decimal(".00001"))
        budget("prompt", "data")
        budget("prompt", "data")
        with self.assertRaises(BudgetExceeded):
            budget("prompt", "data")
        self.assertEqual(len(calls), 2)

    def test_session_limits_reconcile_usage_and_block_before_call(self):
        limits = SessionLimits(input_tokens=100, output_tokens=100, attempts=1,
                               seconds=10, request_input_tokens=20, request_output_tokens=20)
        for _ in range(2):
            budget = SessionBudget(limits)
            budget(lambda *_: ModelResponse("ok", 3, 4), "prompt", "data")
            self.assertEqual((budget.input_tokens, budget.output_tokens), (3, 4))
            with self.assertRaises(BudgetExceeded):
                budget(lambda *_: self.fail("provider called"), "prompt", "data")

    def test_resource_stop_is_scored_and_the_next_assignment_runs(self):
        import io
        import json

        from discovery.evaluation import EvaluationCase, run_smoke

        def discovery(prompt, _):
            if '"verdict"' in prompt:
                self.fail("B+R reviewer should exceed the one-attempt session limit")
            if '"patch"' in prompt:
                return '{"patch":{"operations":[]},"action":{"mode":"answer","reply":"Recorded."}}'
            if '"operations"' in prompt:
                return '{"operations":[]}'
            return '{"reply":"Recorded."}'

        def support(prompt, _):
            if prompt.startswith("Act as"):
                return '{"stop_requested":true,"reply":null}'
            if prompt.startswith("Assess"):
                return '{"ratings":[{"target_id":"goal","resolution":"unresolved","evidence_ids":[]}]}'
            return '{"brief":"No further discussion."}'

        trace = io.StringIO()
        limits = SessionLimits(input_tokens=10, output_tokens=10, attempts=1,
                               seconds=10, request_input_tokens=10, request_output_tokens=10)
        case = EvaluationCase(id="limit", initial_request="Daily counts.", persona="Stop.",
                              targets={"goal": "Describe the goal."})
        report = run_smoke(discovery, support, trace, case=case, seed=2,
                           comparison="paired", session_limits=limits)
        self.assertEqual(set(report["runs"]), {"A", "B", "B+R"})
        self.assertEqual(report["runs"]["B"]["stop_reason"], "requester_stop")
        self.assertEqual(report["runs"]["B+R"]["stop_reason"], "discovery_resource_limit")
        events = [json.loads(line) for line in trace.getvalue().splitlines()]
        self.assertEqual(sum(row["event"] == "result" for row in events), 3)

    def test_cli_split_budgets_stop_at_overall_cap(self):
        import io
        import json
        from contextlib import redirect_stdout
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from discovery.evaluation import main

        roles = ("discovery", "requester", "judge", "normalizer")
        env = {"DISCOVERY_MODEL_ENDPOINT": "https://example.test/v1/chat/completions",
               "DISCOVERY_MODEL_NAME": "discovery"}
        for role in roles[1:]:
            env[f"EVALUATION_{role.upper()}_MODEL_ENDPOINT"] = env["DISCOVERY_MODEL_ENDPOINT"]
            env[f"EVALUATION_{role.upper()}_MODEL_NAME"] = role
        pricing = {"usd": "5", "request_input_tokens": 100,
                   "input_usd_per_token": ".01", "output_usd_per_token": ".00001"}
        config = {**dict.fromkeys(roles, pricing), "overall_usd": "1.10"}
        manifest = Path(__file__).parent / "fixtures/evaluation/aa-development.json"

        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.jsonl"
            budget = Path(directory) / "budget.json"
            budget.write_text(json.dumps(config))
            argv = ["evaluation", "--manifest", str(manifest), "--trace", str(trace),
                    "--split-models", "--budget-config", str(budget)]
            output = io.StringIO()
            with (
                patch.dict("os.environ", env, clear=True),
                patch("sys.argv", argv),
                patch("discovery.evaluation.ChatCompletionsModel.complete",
                      return_value=ModelResponse('{"reply":"Recorded."}', 5, 2)) as complete,
                redirect_stdout(output),
                self.assertRaises(SystemExit) as stopped,
            ):
                main()
            self.assertEqual(stopped.exception.code, 2)
            complete.assert_called_once()
            report = json.loads(output.getvalue())
            self.assertEqual(report["blocked_request"]["stage"], "simulate")
            self.assertEqual(report["blocked_request"]["limit"], "overall_usd")
            self.assertEqual(report["conservative_cost_by_role_usd"]["discovery"], "0.05002")
            self.assertEqual(report["conservative_cost_by_role_usd"]["requester"], "0")
