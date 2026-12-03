from unittest import TestCase

from discovery.graph import build_b, build_br
from discovery.state import Action, Preview, Proposal, Review


class SessionControlTests(TestCase):
    def test_natural_stop_is_logged_without_calling_discovery(self):
        def unexpected(_):
            self.fail("A stop request must bypass discovery")

        for graph in (
            build_b(propose=unexpected, validate=unexpected),
            build_br(
                extract=unexpected,
                validate=unexpected,
                review=unexpected,
                plan=unexpected,
            ),
        ):
            with self.subTest(graph=graph):
                result = graph.turn("s", "請先停止探索，不用再問了。")
                self.assertEqual(result.snapshot.status, "paused")
                self.assertEqual(result.snapshot.revision, 0)
                self.assertEqual(
                    result.snapshot.messages[0].text, "請先停止探索，不用再問了。"
                )
                self.assertEqual(result.control_event.kind, "stop")
                self.assertEqual(result.control_event.source, "user_message")
                self.assertEqual(
                    result.control_event.message_id, result.snapshot.messages[0].id
                )
                self.assertEqual(result.snapshot.questions, ())

    def test_stop_as_requirement_or_quoted_example_remains_content(self):
        graph = build_b(
            propose=lambda _: Proposal((), Action("Discussed")),
            validate=lambda _: Preview(()),
        )
        for text in (
            "停止通知後需要留紀錄",
            "The button should say 'stop asking'.",
            "不要停止探索",
        ):
            with self.subTest(text=text):
                self.assertIsNone(graph.turn("s", text).control_event)

    def test_pause_clears_recommendation_and_export_preserves_it(self):
        graph = build_br(
            extract=lambda _: (),
            validate=lambda _: Preview(()),
            review=lambda _: Review("converged", "Ready"),
            plan=lambda _: Action("Summary"),
        )
        ready = graph.turn("s", "Dashboard").snapshot
        self.assertEqual(graph.export_snapshot("s"), ready)
        stopped = graph.turn("s", "Let's pause here.").snapshot
        self.assertEqual(stopped.status, "paused")
        with self.assertRaises(ValueError):
            graph.confirm("s", ready.recommendation)
