import unittest

from discovery.checkpointing import default_checkpointer
from discovery.graph import build_b, build_br
from discovery.nodes import emit_reply_delta
from discovery.state import Action, DiscoveryFinding, Preview, Proposal, Review
from discovery.web import derived_lookup_offer


class GraphStreamTests(unittest.TestCase):
    def test_b_turn_yields_progress_then_done_outcome(self):
        graph = build_b(
            propose=lambda _: Proposal(
                ("keep", "drop"), Action("Which team?", "Which team?")
            ),
            validate=lambda _: Preview(("keep",), ("drop",)),
        )

        events = list(graph.stream_turn("session", "Draft a dashboard"))

        self.assertTrue(any(kind == "progress" for kind, _ in events))
        self.assertEqual(events[-1][0], "done")
        stages = [payload["stage"] for kind, payload in events if kind == "progress"]
        self.assertIn("propose", stages)
        self.assertIn("commit", stages)
        outcome = events[-1][1]
        self.assertEqual(outcome.snapshot.items, ("keep",))
        self.assertEqual(outcome.snapshot.revision, 1)
        self.assertIn("keep", outcome.response)
        self.assertNotIn("drop", outcome.response)
        self.assertEqual(graph.export_snapshot("session"), outcome.snapshot)

    def test_lookup_interrupt_ends_with_done_and_offer(self):
        calls = []
        finding = DiscoveryFinding(
            "Public docs may change options.",
            "rd",
            False,
            "Provider options.",
            (),
            (),
            None,
            public_lookup=True,
        )
        graph = build_br(
            extract=lambda _: (),
            validate=lambda _: Preview(()),
            review=lambda _: Review("continue", "Need docs.", (finding,)),
            plan=lambda _: Action("After lookup"),
            lookup=lambda: calls.append("lookup") or (),
            checkpointer=default_checkpointer(),
        )

        events = list(graph.stream_turn("session", "Need public coverage?"))

        self.assertEqual(calls, [])
        stages = [payload["stage"] for kind, payload in events if kind == "progress"]
        self.assertIn("review", stages)
        self.assertEqual(events[-1][0], "done")
        self.assertIsNotNone(events[-1][1])
        self.assertTrue(derived_lookup_offer(graph, "session"))

    def test_confirm_interrupt_done_carries_recommendation(self):
        graph = build_br(
            extract=lambda _: (),
            validate=lambda state: Preview(state["base"].items),
            review=lambda _: Review("converged", "No valuable follow-up"),
            plan=lambda _: Action("Summary"),
            checkpointer=default_checkpointer(),
        )

        events = list(graph.stream_turn("session", "Dashboard"))

        stages = [payload["stage"] for kind, payload in events if kind == "progress"]
        self.assertIn("plan", stages)
        self.assertIn("commit", stages)
        self.assertEqual(events[-1][0], "done")
        outcome = events[-1][1]
        self.assertEqual(outcome.snapshot.status, "awaiting_confirmation")
        self.assertIsNotNone(outcome.snapshot.recommendation)
        self.assertIn("Summary", outcome.response)

    def test_plan_reply_streams_natural_language_tokens_only(self):
        def extract(_state):
            emit_reply_delta('{"operations"')
            return ()

        def review(_state):
            emit_reply_delta('{"verdict"')
            return Review("continue", "Keep going.")

        def plan(_state):
            emit_reply_delta("Hel")
            emit_reply_delta("lo")
            return Action("Hello")

        graph = build_br(
            extract=extract,
            validate=lambda _: Preview(()),
            review=review,
            plan=plan,
        )

        events = list(graph.stream_turn("session", "Draft a dashboard"))

        tokens = [payload["text"] for kind, payload in events if kind == "token"]
        self.assertEqual(tokens, ["Hel", "lo"])
        self.assertNotIn('{"operations"', tokens)
        self.assertNotIn('{"verdict"', tokens)
        self.assertEqual(events[-1][0], "done")
        self.assertIn("Hello", events[-1][1].response)
