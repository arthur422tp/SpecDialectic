import json
import unittest

from discovery.sse import STREAMABLE_ACTIONS, format_sse, is_streamable_action


class SseHelperTests(unittest.TestCase):
    def test_streamable_actions(self):
        self.assertTrue(is_streamable_action("message"))
        self.assertTrue(is_streamable_action("confirm"))
        self.assertFalse(is_streamable_action("pause"))
        self.assertEqual(
            STREAMABLE_ACTIONS,
            frozenset({"message", "lookup", "skip_lookup", "confirm"}),
        )

    def test_format_sse_round_trip_shape(self):
        raw = format_sse("progress", {"stage": "review"}).decode()
        self.assertIn("event: progress\n", raw)
        data_line = next(line for line in raw.splitlines() if line.startswith("data: "))
        self.assertEqual(json.loads(data_line.removeprefix("data: ")), {"stage": "review"})
        self.assertTrue(raw.endswith("\n\n"))


if __name__ == "__main__":
    unittest.main()
