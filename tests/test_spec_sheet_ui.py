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

    def test_spec_sheet_tokens_and_structure(self):
        css = (ROOT / "frontend/style.css").read_text(encoding="utf-8")
        for token in (
            "#f3efe4",
            "#1c1915",
            "#6e665c",
            "#e3dacb",
            "#cfc6b6",
            "#8c3a32",
            "#e7e0d2",
            '"Songti TC"',
            '"Avenir Next"',
            "color-scheme: light",
            "font: 16px/1.5",
            "letter-spacing: 0.12em",
            "max-width: 38rem",
            "minmax(0, 1.22fr) minmax(0, 1fr)",
            "grid-template-columns: 6.5rem 1fr",
            "max-width: 760px",
            "grid-template-columns: 1fr",
            "border-bottom: 1px solid var(--ink)",
            "outline: 2px solid var(--ink)",
            "outline-offset: 2px",
            "box-shadow: inset 2px 0 0 var(--mark)",
            "opacity: .6",
            "cursor: wait",
            "cursor: pointer",
        ):
            self.assertIn(token, css)
        self.assertIn("section.draft-open", css)
        self.assertIn("h2.draft-open + ul", css)
        for gone in (
            "#235c47",
            "#213d33",
            "#e6f0e8",
            "#5f9a78",
            "border-radius: 16px",
            "border-radius: 20px",
            "border-radius: 10px",
            "border-radius: 8px",
            "border-radius: 7px",
        ):
            self.assertNotIn(gone, css)


if __name__ == "__main__":
    unittest.main()
