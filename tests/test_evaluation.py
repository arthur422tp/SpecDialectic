import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from discovery.evaluation import (
    BudgetExceeded,
    DevelopmentManifest,
    EvaluationCase,
    LunaBudget,
    aggregate_aa,
    main,
    run_manifest,
    run_smoke,
)
from discovery.llm import ModelResponse, ModelResponseError


class EvaluationTests(unittest.TestCase):
    def test_manifest_routes_judge_and_normalizer_to_their_own_models(self):
        case = EvaluationCase(id="timing", initial_request="Daily counts.",
                              persona="A requester.", targets={"timing": "Daily counts."})
        manifest = DevelopmentManifest(version=1, split="synthetic-development", cases=(case,))

        def simulator(instruction, context):
            self.assertIn("Act as", instruction)
            self.assertEqual(set(json.loads(context)), {"persona", "transcript"})
            return '{"reply":null,"stop_requested":true}'

        def judge(instruction, context):
            self.assertIn("Assess", instruction)
            self.assertEqual(set(json.loads(context)), {"targets", "transcript"})
            return '{"ratings":[{"target_id":"timing","resolution":"unresolved","resolved_at_message_id":null,"evidence_ids":[]}]}'

        def normalizer(instruction, context):
            self.assertEqual(set(json.loads(context)), {"transcript"})
            return '{"brief":"Daily counts."}'

        trace = io.StringIO()
        result = run_manifest(
            lambda *_: '{"reply":"Which days?"}', simulator, trace, manifest,
            seed=2, judge=judge, normalizer=normalizer,
        )
        for run in result["cases"][0]["runs"].values():
            self.assertEqual(run["stop_reason"], "requester_stop")
            self.assertFalse(run["judge_error"])
            self.assertFalse(run["normalizer_error"])

    def test_split_model_cli_records_role_versions_and_caps_completions(self):
        manifest = Path(__file__).parent / "fixtures/evaluation/aa-development.json"
        endpoint = "https://example.test/v1/chat/completions"
        env = {"DISCOVERY_MODEL_ENDPOINT": endpoint, "DISCOVERY_MODEL_NAME": "discovery-version"}
        for role in ("requester", "judge", "normalizer"):
            env[f"EVALUATION_{role.upper()}_MODEL_ENDPOINT"] = endpoint
            env[f"EVALUATION_{role.upper()}_MODEL_NAME"] = f"{role}-version"
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.jsonl"
            with (
                patch.dict("os.environ", env, clear=True),
                patch("sys.argv", ["evaluation", "--manifest", str(manifest),
                                   "--trace", str(trace), "--split-models"]),
                patch("discovery.evaluation.ChatCompletionsModel") as client,
                patch("discovery.evaluation.run_manifest", return_value={}) as run,
                redirect_stdout(io.StringIO()),
            ):
                main()
            config = json.loads(trace.read_text().splitlines()[0])
        self.assertEqual(config["models"], {
            role: f"{role}-version" for role in ("discovery", "requester", "judge", "normalizer")
        })
        self.assertEqual(client.call_count, 4)
        self.assertTrue(all(call.kwargs["max_completion_tokens"] == 8192 for call in client.call_args_list))
        self.assertIn("judge", run.call_args.kwargs)
        self.assertIn("normalizer", run.call_args.kwargs)

    def test_reported_usage_on_failed_response_releases_unused_reservation(self):
        audit = []
        def incomplete(*_):
            raise ModelResponseError("provider_output_limit", usage=ModelResponse("", 100, 8192))
        budget = LunaBudget(incomplete, Decimal("0.25"))

        for _ in range(2):
            with self.assertRaisesRegex(ModelResponseError, "provider_output_limit"):
                budget("instruction", "context", audit=lambda event, **fields: audit.append((event, fields)))
        self.assertEqual(budget.reserved, Decimal("0.01232800"))
        self.assertTrue(all(name == "provider_call" and fields["usage_reconciled"] for name, fields in audit))
        self.assertEqual(audit[0][1]["output_tokens"], 8192)
    def test_budget_stop_retains_failed_attempt_and_writes_partial_summary(self):
        case = EvaluationCase(id="timing", initial_request="Daily counts.", persona="A requester.",
                              targets={"timing": "Daily counts."})
        manifest = DevelopmentManifest(version=1, split="synthetic-development", cases=(case,))
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / "manifest.json"
            trace_path = Path(directory) / "trace.jsonl"
            manifest_path.write_text(manifest.model_dump_json())
            output = io.StringIO()
            with (
                patch.dict("os.environ", DISCOVERY_MODEL_ENDPOINT="https://api.openai.com/v1/chat/completions",
                           DISCOVERY_MODEL_NAME="gpt-6-luna"),
                patch("sys.argv", ["evaluation", "--manifest", str(manifest_path),
                                   "--trace", str(trace_path), "--budget-usd", "0.25"]),
                patch("discovery.evaluation.ChatCompletionsModel.complete", side_effect=TimeoutError) as complete,
                redirect_stdout(output),
                self.assertRaises(SystemExit) as stopped,
            ):
                main()
            self.assertEqual(stopped.exception.code, 2)
            complete.assert_called_once()
            report = json.loads(output.getvalue())
            self.assertEqual(report["status"], "budget_stop")
            self.assertEqual({r["status"] for r in report["assignments"]}, {"interrupted", "not_started"})
            self.assertEqual(report["blocked_request"]["stage"], "discovery")
            rows = [json.loads(line) for line in trace_path.read_text().splitlines()]
            (call,) = [row for row in rows if row["event"] == "provider_call"]
            self.assertEqual(call["error"], "TimeoutError")
            self.assertFalse(call["usage_reconciled"])
            self.assertEqual(call["retained_usd"], report["conservative_cost_usd"])
            self.assertEqual(rows[-1]["report"], report)

    def test_conversational_acceptance_closes_a_without_formal_completion(self):
        case = EvaluationCase(id="accept", initial_request="We agreed on daily counts.",
                              persona="Accept an accurate summary.", targets={"timing": "Daily counts."})
        def discovery(*_):
            return '{"reply":"Daily counts are agreed. Please confirm or correct."}'

        def support(instruction, _payload):
            if "Act as" in instruction:
                return '{"reply":null,"stop_requested":false,"confirm_requested":true}'
            if "Assess" in instruction:
                return '{"ratings":[{"target_id":"timing","resolution":"supported","resolved_at_message_id":"m1","evidence_ids":["m1"]}]}'
            return '{"brief":"Daily counts are agreed."}'

        trace = io.StringIO()
        report = run_smoke(discovery, support, trace, case=case, seed=2)
        for run in report["runs"].values():
            self.assertEqual(run["stop_reason"], "requester_stop")
            self.assertEqual(run["status"], "paused")
        rows = [json.loads(line) for line in trace.getvalue().splitlines()]
        stops = [row for row in rows if row.get("control")]
        self.assertEqual(len(stops), 2)
        self.assertTrue(all(row["provider_attempt_count"] == 0 for row in stops))
        self.assertTrue(all(row["simulator_acceptance_without_recommendation"] for row in stops))

    def test_shared_budget_refuses_next_call_and_retains_unknown_usage(self):
        calls = []
        def complete(*args):
            calls.append(args)
            return ModelResponse("{}", 100, 10) if len(calls) == 1 else ModelResponse("{}")

        budget = LunaBudget(complete, Decimal("0.40"))
        budget("first", "{}")
        self.assertEqual(budget.reserved, Decimal("0.00002750"))
        budget("second", "{}")
        with self.assertRaises(BudgetExceeded):
            budget("third", "{}")
        self.assertEqual(len(calls), 2)
    def test_paired_manifest_scores_all_arms_and_explicitly_confirms_latest_summary(self):
        case = EvaluationCase(id="timing", initial_request="We agreed on daily counts.",
                              persona="Confirm an accurate draft.", targets={"timing": "Daily counts."})
        manifest = DevelopmentManifest(version=1, split="synthetic-development", cases=(case,))

        def discovery(instruction, context):
            if "Independently evaluate" in instruction:
                return '{"verdict":"converged","rationale":"Cadence is settled.","findings":[]}'
            if "Follow the review" in instruction:
                return '{"mode":"summarize","reply":"Daily counts are agreed."}'
            if "Apply the following JSON schema" in instruction:
                if "Direct" in instruction or "primary discussion action" in instruction:
                    return '{"patch":{"operations":[]},"action":{"mode":"summarize","reply":"Daily counts are agreed."}}'
                return '{"operations":[]}'
            self.assertIsInstance(json.loads(context), list)
            return '{"reply":"Daily counts are agreed."}'

        def support(instruction, payload):
            data = json.loads(payload)
            if "Act as" in instruction:
                if "Please confirm this draft" in data["transcript"][-1]["text"]:
                    return '{"reply":null,"stop_requested":false,"confirm_requested":true}'
                return '{"reply":null,"stop_requested":true}'
            if "Assess" in instruction:
                self.assertEqual(set(data), {"transcript", "targets"})
                return '{"ratings":[{"target_id":"timing","resolution":"supported","resolved_at_message_id":"m1","evidence_ids":["m1"]}]}'
            self.assertEqual(set(data), {"transcript"})
            return '{"brief":"Daily counts are agreed."}'

        trace = io.StringIO()
        report = run_manifest(discovery, support, trace, manifest, seed=2, comparison="paired")
        runs = report["cases"][0]["runs"]
        self.assertEqual(set(runs), {"A", "B", "B+R"})
        self.assertEqual(runs["B+R"]["stop_reason"], "confirmed_convergence")
        self.assertEqual(runs["A"]["stop_reason"], "requester_stop")
        self.assertEqual(report["comparisons"]["B vs B+R"]["mean"], 0)
        rows = [json.loads(line) for line in trace.getvalue().splitlines()]
        self.assertEqual(sum(row["event"] == "confirm" for row in rows), 1)

    def test_explicit_simulated_stop_skips_finalization_even_with_natural_stop_text(self):
        def discovery(_instruction, context):
            self.assertEqual(len(json.loads(context)), 1)
            return '{"reply":"What else should we decide?"}'

        def support(instruction, _payload):
            if "Act as" in instruction:
                return '{"reply":"The draft looks good. Please stop asking now.","stop_requested":true}'
            if "Assess" in instruction:
                return '{"ratings":[{"target_id":"scope","resolution":"unresolved","resolved_at_message_id":null,"evidence_ids":[]}]}'
            return '{"brief":"Scope is open."}'

        case = EvaluationCase(id="stop", initial_request="Help with the draft",
                              persona="Stop once asked.", targets={"scope": "Define scope."})
        trace = io.StringIO()
        report = run_smoke(discovery, support, trace, case=case, seed=2)
        self.assertTrue(all(run["stop_reason"] == "requester_stop" for run in report["runs"].values()))
        rows = [json.loads(line) for line in trace.getvalue().splitlines()]
        controls = [row for row in rows if row.get("control")]
        self.assertEqual(len(controls), 2)
        self.assertTrue(all(row["control"]["kind"] == "stop" for row in controls))
        self.assertTrue(all(row["provider_attempt_count"] == 0 for row in controls))
        self.assertTrue(all("Please stop" in row["requester_stop_text"] for row in controls))

    def test_aa_keeps_scoring_labels_out_of_simulation_and_counts_failed_judge(self):
        seen = {"simulate": 0, "judge": 0}
        def discovery(_instruction, _context):
            return '{"reply":"When will the team use it?","question":"When will the team use it?"}'

        def support(instruction, payload):
            context = json.loads(payload)
            if "Act as" in instruction:
                seen["simulate"] += 1
                self.assertNotIn("targets", context)
                self.assertNotIn("arm", context)
                return '{"reply":"We use it at the morning meeting.","stop_requested":false}'
            if "Assess" in instruction:
                seen["judge"] += 1
                self.assertEqual(set(context), {"transcript", "targets"})
                self.assertTrue(all(set(m) == {"id", "role", "text"} for m in context["transcript"]))
                if seen["judge"] == 1:
                    return '{"ratings":[{"target_id":"timing","resolution":"supported","resolved_at_message_id":"m3","evidence_ids":["m3"]}]}'
                return '{"ratings":[]}'
            self.assertEqual(set(context), {"transcript"})
            return '{"brief":"The requester uses the report every morning."}'

        trace = io.StringIO()
        case = EvaluationCase(
            id="time", initial_request="Help me track orders",
            persona="You use the numbers in a morning meeting.",
            targets={"timing": "Explain when the report will be used."},
        )
        report = run_smoke(discovery, support, trace, case=case, seed=2)
        self.assertEqual(seen, {"simulate": 2, "judge": 2})
        self.assertEqual(sorted(run["residual"] for run in report["runs"].values()), [0, 1])
        self.assertTrue(any(run["judge_error"] for run in report["runs"].values()))
        self.assertEqual(report["aa"]["mae"], 1)
        self.assertIn("brief", trace.getvalue())

    def test_aa_aggregates_paired_differences_and_resamples_at_case_level(self):
        metrics = aggregate_aa([0, 2, -1], seed=7)
        self.assertEqual(metrics["mean"], 1 / 3)
        self.assertEqual(metrics["mae"], 1)
        self.assertAlmostEqual(metrics["rmse"], (5 / 3) ** 0.5)
        self.assertEqual(metrics["sign_counts"], {"positive": 1, "zero": 1, "negative": 1})
        self.assertEqual(metrics["mean_interval_95"], aggregate_aa([0, 2, -1], seed=7)["mean_interval_95"])

    def test_manifest_runs_two_fresh_sessions_per_case(self):
        manifest = DevelopmentManifest(
            version=1, split="synthetic-development",
            cases=tuple(
                EvaluationCase(id=key, initial_request=f"Help with {key}", persona=key,
                               targets={key: "A material question."})
                for key in ("orders", "returns")
            ),
        )
        contexts = []

        def discovery(_instruction, payload):
            contexts.append(json.loads(payload))
            return '{"reply":"What do you need to decide?"}'

        def support(instruction, payload):
            if "Act as" in instruction:
                return '{"reply":null,"stop_requested":true}'
            if "Assess" in instruction:
                (target,) = json.loads(payload)["targets"]
                return json.dumps({"ratings": [{
                    "target_id": target, "resolution": "unresolved",
                    "resolved_at_message_id": None, "evidence_ids": [],
                }]})
            return '{"brief":"The decision is unknown."}'

        report = run_manifest(discovery, support, io.StringIO(), manifest, seed=4)
        self.assertEqual({case["case_id"] for case in report["cases"]}, {"orders", "returns"})
        self.assertEqual(report["aa"]["pairs"], 2)
        self.assertEqual(report["aa"]["sign_counts"]["zero"], 2)
        self.assertEqual(len(contexts), 4)
        self.assertTrue(all(len(context) == 1 for context in contexts))
