import io
import json
import unittest

from discovery.evaluation import DevelopmentManifest, EvaluationCase, aggregate_aa, run_manifest, run_smoke


class EvaluationTests(unittest.TestCase):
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
