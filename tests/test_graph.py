from unittest import TestCase

from discovery.graph import build_b, build_br
from discovery.state import Action, Preview, Proposal, Review


def fail(_):
    raise TimeoutError


class GraphTests(TestCase):
    def test_b_commits_only_validated_changes_and_records_actual_question(self):
        graph = build_b(
            propose=lambda _: Proposal(
                ("keep", "drop"), Action("Which team?", "Which team?")
            ),
            validate=lambda _: Preview(("keep",), ("drop",)),
        )

        result = graph.turn("session", "Draft a dashboard")

        self.assertEqual(result.snapshot.items, ("keep",))
        self.assertEqual(result.snapshot.revision, 1)
        self.assertEqual(result.snapshot.questions, ("Which team?",))
        self.assertEqual(result.rejected_operations, ("drop",))
        self.assertIn("keep", result.response)
        self.assertNotIn("drop", result.response)

    def test_repeated_invocations_use_only_same_session_committed_context(self):
        graph = build_b(
            propose=lambda state: Proposal(
                (), Action(f"History: {len(state['base'].messages)}")
            ),
            validate=lambda state: Preview(state["base"].items),
        )

        graph.turn("one", "First")
        self.assertEqual(graph.turn("one", "Second").response, "History: 2")
        self.assertEqual(graph.turn("two", "First").response, "History: 0")
        self.assertEqual(graph.export_snapshot("one").revision, 0)

    def test_next_turn_can_read_previous_committed_outcome(self):
        def propose(state):
            previous = state["previous_outcome"]
            reply = "No previous turn" if previous is None else previous.response
            return Proposal((), Action(reply))

        graph = build_b(propose=propose, validate=lambda _: Preview(()))
        first = graph.turn("session", "First")
        self.assertEqual(graph.turn("session", "Second").response, first.response)

    def test_malformed_review_and_reply_fall_back_safely(self):
        for review, plan in (
            (
                lambda _: Review("converged", None),
                lambda _: self.fail("Unexpected plan"),
            ),
            (lambda _: Review("converged", "Ready"), lambda _: Action(None)),
        ):
            with self.subTest(review=review):
                graph = build_br(
                    extract=lambda _: (),
                    validate=lambda _: Preview(()),
                    review=review,
                    plan=plan,
                )
                result = graph.turn("session", "Dashboard")
                self.assertEqual(result.review.verdict, "inconclusive")
                self.assertIsNone(result.snapshot.recommendation)

    def test_extraction_timeout_retains_input_and_base_without_review(self):
        def unexpected(_):
            self.fail("Review and validation must be skipped after extraction failure")

        graph = build_br(
            extract=fail, validate=unexpected, review=unexpected, plan=unexpected
        )
        result = graph.turn("session", "Keep my message")

        self.assertEqual(result.snapshot.messages[0].text, "Keep my message")
        self.assertEqual(result.snapshot.items, ())
        self.assertEqual(result.snapshot.status, "exploring")
        self.assertIsNone(result.snapshot.recommendation)

    def test_invalid_envelope_keeps_previous_draft_and_skips_review(self):
        def validate(state):
            if state["raw_patch"] is None:
                raise ValueError("Invalid patch envelope")
            return Preview(("dashboard",))

        graph = build_br(
            extract=lambda state: () if not state["base"].items else None,
            validate=validate,
            review=lambda _: Review("converged", "No valuable follow-up"),
            plan=lambda _: Action("Summary"),
        )
        previous = graph.turn("session", "Build a dashboard").snapshot
        result = graph.turn("session", "New input")

        self.assertEqual(result.snapshot.items, previous.items)
        self.assertEqual(result.snapshot.revision, previous.revision)
        self.assertIsNone(result.review)
        self.assertIsNone(result.snapshot.recommendation)
        self.assertIn(
            "New input", [message.text for message in result.snapshot.messages]
        )

    def test_continue_uses_review_and_preview(self):
        graph = build_br(
            extract=lambda _: ("dashboard",),
            validate=lambda state: Preview(state["raw_patch"]),
            review=lambda state: Review("continue", state["preview"].items[0]),
            plan=lambda state: Action(state["review"].summary),
        )

        result = graph.turn("session", "Dashboard")

        self.assertIn("dashboard", result.response)
        self.assertEqual(result.snapshot.status, "exploring")
        self.assertEqual(result.snapshot.questions, ())

    def test_review_routes_and_failure_preserve_valid_preview(self):
        for verdict in ("blocked", "inconclusive", "timeout"):
            with self.subTest(verdict=verdict):
                graph = build_br(
                    extract=lambda _: ("dashboard",),
                    validate=lambda state: Preview(state["raw_patch"]),
                    review=fail
                    if verdict == "timeout"
                    else lambda _: Review(verdict, "Need API access"),
                    plan=lambda _: self.fail("Planner must be skipped"),
                )
                result = graph.turn("session", "Dashboard")

                self.assertEqual(result.snapshot.items, ("dashboard",))
                self.assertEqual(result.snapshot.status, "exploring" if verdict == "timeout" else "paused")
                expected = "inconclusive" if verdict == "timeout" else verdict
                self.assertEqual(result.review.verdict, expected)
                self.assertIsNone(result.snapshot.recommendation)
                if verdict == "blocked":
                    self.assertIn("Need API access", result.response)

    def test_invalid_convergence_reply_downgrades_to_inconclusive(self):
        graph = self.converging_graph(lambda _: Action("Who?", "Who?"))
        result = graph.turn("session", "Dashboard")

        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertEqual(result.snapshot.status, "paused")
        self.assertEqual(result.snapshot.questions, ())

    def test_planner_timeout_downgrades_to_inconclusive(self):
        result = self.converging_graph(fail).turn("session", "Dashboard")

        self.assertEqual(result.review.verdict, "inconclusive")
        self.assertIsNone(result.snapshot.recommendation)

    def test_new_message_invalidates_confirmation_even_at_same_revision(self):
        graph = self.converging_graph()
        first = graph.turn("session", "Dashboard").snapshot
        latest = graph.turn("session", "Still the same").snapshot

        self.assertEqual(first.revision, latest.revision)
        self.assertEqual(latest.status, "awaiting_confirmation")
        with self.assertRaises(ValueError):
            graph.confirm("session", first.recommendation)
        self.assertEqual(
            graph.confirm("session", latest.recommendation).status, "completed"
        )
        self.assertEqual(graph.resume("session").status, "exploring")

    def test_pause_and_budget_stop_skip_model_calls_and_allow_snapshot(self):
        def unexpected(_):
            self.fail("Stop must skip model calls")

        graph = build_br(
            extract=unexpected, validate=unexpected, review=unexpected, plan=unexpected
        )
        for command in ("pause", "stop", "budget_stop"):
            with self.subTest(command=command):
                result = graph.turn("session", command=command)
                self.assertEqual(result.snapshot.status, "paused")
                self.assertEqual(graph.export_snapshot("session"), result.snapshot)
                with self.assertRaises(ValueError):
                    graph.confirm("session", result.snapshot.recommendation)

    def converging_graph(self, plan=lambda _: Action("Summary")):
        return build_br(
            extract=lambda _: (),
            validate=lambda state: Preview(state["base"].items),
            review=lambda _: Review("converged", "No valuable follow-up"),
            plan=plan,
        )
