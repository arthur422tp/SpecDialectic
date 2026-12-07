import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SpecSheetUiTests(unittest.TestCase):
    def test_discovery_open_question_section_is_marked(self):
        text = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
        self.assertIn(
            'if (category === "open_question") section.className = "draft-open";',
            text,
        )

    def test_rd_open_group_heading_is_marked(self):
        text = (ROOT / "frontend/rd.js").read_text(encoding="utf-8")
        self.assertIn(
            'if (label === "待釐清的事項") title.className = "draft-open";',
            text,
        )


if __name__ == "__main__":
    unittest.main()
