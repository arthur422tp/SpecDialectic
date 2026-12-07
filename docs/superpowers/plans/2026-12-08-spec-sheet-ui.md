# Spec Sheet UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle the three shared frontend pages as one paper spec sheet, without changing copy, control flow, or layout structure.

**Architecture:** Lock the two `draft-open` class hooks and the CSS tokens with unittest source checks, then replace `frontend/style.css` in one pass. HTML stays as it is. Browser checks cover the pages a local pilot can open without a model call.

**Tech Stack:** Existing static frontend (`frontend/style.css`, `frontend/app.js`, `frontend/rd.js`), Python 3.11 unittest, `uv run --locked python -m discovery.web`.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-08-spec-sheet-ui-design.md`
- Paper `#f3efe4`, ink `#1c1915`, quiet `#6e665c`, hairline `#e3dacb`, edge `#cfc6b6`, mark `#8c3a32`, reply flash `#e7e0d2`
- Serif stack: `"Iowan Old Style", Palatino, "Songti TC", "PMingLiU", serif`
- Sans stack: `"Avenir Next", "PingFang TC", "Hiragino Sans CNS", sans-serif`
- Body 16px / line-height 1.5. Masthead letter-spacing `0.12em` only. No other tracking
- `color-scheme: light`. System fonts only. No webfont request. No dark theme
- Do not change visible copy, element ids, `hidden`, form field names, request logic, or button enablement
- Do not edit `frontend/index.html`, `frontend/rd.html`, `frontend/platform.html`, `frontend/platform.js`, README, or `docs/images`
- Entry max-width stays `38rem`. Draft workspace stays two columns (`minmax(0, 1.22fr) minmax(0, 1fr)`). At `max-width: 760px`, that grid becomes one column
- Primary control is a transparent button with `border-bottom: 1px solid #1c1915`. Secondary buttons have no fill and no underline. Disabled buttons stay `opacity: .6; cursor: wait`. Enabled buttons stay `cursor: pointer`. Hover adds no fill
- Focus: `outline: 2px solid #1c1915; outline-offset: 2px`
- Red left rule (`box-shadow: inset 2px 0 0 #8c3a32`) only on `#error`, `section.draft-open`, and `h2.draft-open` plus the adjacent `ul`
- Tests: unittest, same style as `tests/test_ops_scripts.py`. No pytest and no new frontend test runner
- Commit per task. Do not push unless the human asks

## File map

| File | Responsibility |
| --- | --- |
| `tests/test_spec_sheet_ui.py` | Source locks for the class hook and the CSS tokens |
| `frontend/app.js` | Add `draft-open` on open-question draft sections |
| `frontend/rd.js` | Add `draft-open` on the existing 「待釐清的事項」 heading |
| `frontend/style.css` | The whole spec-sheet visual system |

---

### Task 1: Mark open-question groups

**Files:**
- Create: `tests/test_spec_sheet_ui.py`
- Modify: `frontend/app.js` (inside `renderDraft`, immediately after the section element is created)
- Modify: `frontend/rd.js` (inside `render`, immediately after `title.textContent = label`)

**Interfaces:**
- Consumes: existing `category` in `renderDraft`; existing `label` in `rd.js` `render`
- Produces: `section.className = "draft-open"` when `category === "open_question"`; `title.className = "draft-open"` when `label === "待釐清的事項"`. Later CSS targets `section.draft-open`, `h2.draft-open`, and `h2.draft-open + ul`

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`

Expected: FAIL. Both assertions report the exact line is absent.

- [ ] **Step 3: Add the two class assignments**

In `frontend/app.js`, inside `renderDraft`, after `const section = document.createElement("section");`:

```javascript
    if (category === "open_question") section.className = "draft-open";
```

In `frontend/rd.js`, inside `render`, after `title.textContent = label;`:

```javascript
    if (label === "待釐清的事項") title.className = "draft-open";
```

Do not change any other line in either file. The displayed heading stays 「待釐清的事項」.

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`

Expected: PASS, 2 tests.

- [ ] **Step 5: Commit**

```bash
git add tests/test_spec_sheet_ui.py frontend/app.js frontend/rd.js
git commit -m "$(cat <<'EOF'
test: mark open-question groups for the spec-sheet rule

EOF
)"
```

---

### Task 2: Replace the shared stylesheet

**Files:**
- Modify: `tests/test_spec_sheet_ui.py` (append CSS assertions to `SpecSheetUiTests`)
- Modify: `frontend/style.css` (replace the whole file)

**Interfaces:**
- Consumes: `draft-open` from Task 1
- Produces: the custom properties and selectors listed in the Global Constraints. No later task changes CSS unless the browser check fails

- [ ] **Step 1: Write the failing test**

Append these methods to `SpecSheetUiTests` in `tests/test_spec_sheet_ui.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`

Expected: the two Task 1 tests PASS. `test_spec_sheet_tokens_and_structure` FAIL because the current sheet still has `#213d33` and lacks `#f3efe4`.

- [ ] **Step 3: Replace `frontend/style.css`**

Write this file exactly. It is the whole stylesheet, not a patch.

```css
:root {
  color-scheme: light;
  font: 16px/1.5 "Iowan Old Style", Palatino, "Songti TC", "PMingLiU", serif;
  background: #f3efe4;
  color: #1c1915;
  --paper: #f3efe4;
  --ink: #1c1915;
  --quiet: #6e665c;
  --rule: #e3dacb;
  --edge: #cfc6b6;
  --mark: #8c3a32;
  --sans: "Avenir Next", "PingFang TC", "Hiragino Sans CNS", sans-serif;
  --serif: "Iowan Old Style", Palatino, "Songti TC", "PMingLiU", serif;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--paper); color: var(--ink); }
.masthead {
  background: transparent;
  color: var(--ink);
  display: flex;
  align-items: center;
  gap: 1.2rem;
  padding: .9rem max(5vw, 1rem);
  border-bottom: 1px solid var(--ink);
  font-family: var(--sans);
  font-size: 11px;
  letter-spacing: 0.12em;
}
.masthead a { color: var(--ink); font-weight: 500; text-decoration: none; }
.masthead span { font-size: 11px; }
main { max-width: 1420px; margin: 0 auto; padding: clamp(1rem, 4vw, 3rem); }
.workspace { max-width: 52rem; margin: 0 auto; }
.workspace.has-draft {
  max-width: none;
  display: grid;
  grid-template-columns: minmax(0, 1.22fr) minmax(0, 1fr);
  gap: 0;
  align-items: start;
}
.workspace.has-draft aside { border-left: 1px solid var(--rule); padding-left: 1.25rem; }
.discussion, aside, .entry, .project-card, .wiki-panel {
  background: transparent;
  border: none;
  border-radius: 0;
  min-width: 0;
  box-shadow: none;
}
.entry { max-width: 38rem; margin: 8vh auto 0; padding: clamp(1rem, 5vw, 3rem); }
.entry p { max-width: 31rem; }
.entry form { display: grid; gap: 1rem; justify-items: start; margin-top: 1.5rem; }
.entry label, label, legend { display: grid; gap: .4rem; font-family: var(--sans); }
h1, h2, p { margin: 0; }
h1, h2, .messages article p, .draft-content, .review-text, .entry p {
  font-family: var(--serif);
  font-weight: 500;
}
h1 { font-size: 1.45rem; }
h2 { font-size: 1.2rem; }
.entry p + p { margin-top: .75rem; }
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: .7rem;
  padding: 1.2rem 0;
  border-bottom: 1px solid var(--rule);
  font-family: var(--sans);
}
.muted { color: var(--quiet); font-size: .9rem; font-family: var(--sans); }
.status {
  background: transparent;
  padding: 0;
  border-radius: 0;
  color: var(--quiet);
  font-family: var(--sans);
  font-size: .85rem;
}
.messages {
  min-height: 12rem;
  max-height: min(55vh, 40rem);
  overflow-y: auto;
  display: grid;
  align-content: start;
  gap: .85rem;
  padding: 1rem 0;
}
.messages article {
  border-radius: 0;
  background: transparent;
  padding: .85rem 0;
  max-width: none;
  justify-self: stretch;
}
.messages article.user { background: transparent; justify-self: stretch; }
.messages strong {
  color: var(--quiet);
  font-family: var(--sans);
  font-size: .75rem;
  font-weight: 500;
}
.messages article p { white-space: pre-wrap; overflow-wrap: anywhere; margin-top: .25rem; font-weight: 400; }
.actions, #composer { padding: 0 0 1rem; display: flex; flex-wrap: wrap; gap: .6rem; }
#composer { display: grid; }
#send { justify-self: end; }
button, input, select, textarea { font: inherit; font-family: var(--sans); }
button {
  border-radius: 0;
  border: none;
  background: transparent;
  color: var(--ink);
  padding: .5rem .85rem;
  cursor: pointer;
}
button:hover, button.primary:hover { background: transparent; }
button.primary {
  color: var(--ink);
  background: transparent;
  border: none;
  border-bottom: 1px solid var(--ink);
  border-radius: 0;
}
button:disabled { opacity: .6; cursor: wait; }
:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
input, select, textarea {
  width: 100%;
  padding: .6rem 0;
  border: none;
  border-bottom: 1px solid var(--ink);
  border-radius: 0;
  background: transparent;
  color: inherit;
}
::placeholder { color: var(--quiet); }
textarea { resize: vertical; }
.draft-items {
  max-height: 65vh;
  overflow-y: auto;
  padding: 0;
}
.draft-items section {
  padding: 1rem 0;
  display: grid;
  grid-template-columns: 6.5rem 1fr;
  gap: .5rem .8rem;
}
.draft-items section + section { border-top: 1px solid var(--rule); }
.draft-items h3 {
  color: var(--ink);
  font-family: var(--sans);
  font-size: .75rem;
  font-weight: 500;
  margin: 0;
}
.draft-items ul { margin: 0; padding-left: 1.2rem; }
.draft-items li + li { margin-top: .55rem; }
.draft-content, .draft-meta { white-space: pre-wrap; overflow-wrap: anywhere; }
.draft-meta { margin-top: .2rem; color: var(--quiet); font-family: var(--sans); }
section.draft-open,
h2.draft-open,
h2.draft-open + ul {
  box-shadow: inset 2px 0 0 var(--mark);
  padding-left: .5rem;
}
.chat-record {
  justify-self: start;
  max-width: none;
  padding: .3rem 0;
  border-radius: 0;
  color: var(--quiet);
  background: transparent;
  font-family: var(--sans);
  font-size: .85rem;
  overflow-wrap: anywhere;
}
.public-sources ul { margin: .25rem 0 0; padding-inline-start: 1.2rem; }
.public-sources a, .handoff-panel a, .project-section a {
  color: var(--ink);
  text-decoration: underline;
}
.pending-reply { border-inline-start: 2px solid var(--rule); }
.messages .new-reply { animation: reply-arrived .7s ease-out; }
@keyframes reply-arrived {
  from { background: #e7e0d2; }
}
@media (prefers-reduced-motion: reduce) {
  .messages .new-reply { animation: none; }
}
#error {
  margin: 1rem auto;
  background: transparent;
  color: var(--mark);
  border-radius: 0;
  box-shadow: inset 2px 0 0 var(--mark);
  padding: .75rem 1rem .75rem .75rem;
}
@media (max-width: 760px) {
  .workspace.has-draft { grid-template-columns: 1fr; }
  .workspace.has-draft aside { border-left: none; padding-left: 0; border-top: 1px solid var(--rule); }
  .messages { max-height: 45vh; }
}
.lookup-offer {
  margin: 0 0 1rem;
  padding: .8rem 0;
  border: none;
  border-top: 1px solid var(--rule);
  border-radius: 0;
  background: transparent;
}
.lookup-offer p { margin-bottom: .6rem; }
.lookup-offer button + button { margin-inline-start: .4rem; }
.handoff-panel { padding: 1rem 0; border-top: 1px solid var(--rule); }
.handoff-panel a { margin-inline-end: .5rem; }
.review-text { white-space: pre-wrap; overflow-wrap: anywhere; margin: .75rem 0; font-weight: 400; }
.review-form { display: grid; gap: .65rem; margin: 1rem 0; }
.review-form button { justify-self: start; }
.project-list { display: grid; gap: 0; margin-top: 1rem; }
.project-card, .project-section { padding: .75rem 0; }
.project-card > h2, .project-section > h3 { display: inline-block; margin: 0 1rem .65rem 0; font-family: var(--serif); }
.project-section { border-top: 1px solid var(--rule); margin-top: 0; }
.session-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: .6rem;
  padding: .45rem 0;
  border-bottom: 1px solid var(--rule);
}
.wiki-panel { margin-top: 1.25rem; }
#model-settings {
  border: none;
  border-radius: 0;
  padding: 0;
  margin: 0;
}
#model-settings label { display: grid; margin-bottom: .5rem; }
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`

Expected: PASS, 3 tests.

Then run the existing suite:

Run: `uv run --locked python -m unittest discover -s tests -v`

Expected: the suite is green. `tests.test_platform_postgres` skips unless `TEST_PLATFORM_POSTGRES=1`; do not set that variable for this task.

- [ ] **Step 5: Commit**

```bash
git add tests/test_spec_sheet_ui.py frontend/style.css
git commit -m "$(cat <<'EOF'
feat: restyle the shared frontend as a spec sheet

EOF
)"
```

---

### Task 3: Check the pages in a browser

**Files:**
- Modify: none when the checklist passes
- Test: `tests/test_spec_sheet_ui.py` (re-run only)

**Interfaces:**
- Consumes: Task 2 stylesheet and Task 1 classes
- Produces: a pass/fail note for each checklist row. No new files

- [ ] **Step 1: Re-run the lock tests**

Run: `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`

Expected: PASS, 3 tests.

- [ ] **Step 2: Start the pilot**

From the repo root:

```bash
uv run --locked python -m discovery.web
```

Expected: the process listens on `http://127.0.0.1:8765`. Leave it running until the checklist is done, then stop it.

- [ ] **Step 3: Check the pages a pilot can show without a model**

Open `http://127.0.0.1:8765/` and `http://127.0.0.1:8765/rd`. On a viewport wider than 760px, then again at about 390px wide, confirm:

| Page | Pass when |
| --- | --- |
| `/` masthead | Paper page, ink wordmark, one ink line under the header. No green bar |
| `/` entry | Serif title 「開始需求探索」. Fields are underline only. 「開始測試」 is ink text with an ink underline, not a filled button |
| `/` model fieldset | No boxed card around 「模型 API 設定」 |
| `/rd` error | The alert is ink-red text with a red left rule, not a pink rounded box |
| Keyboard | Tab to 「開始測試」 shows a 2px ink outline |
| Narrow `/` | The entry remains one column and readable. No horizontal overflow of the form |

`/rd` without a token does not reveal the review form. Do not invent a handoff token. A draft column and the platform login page are not available from `discovery.web` alone. Do not start Postgres or call a model to manufacture them. Record those two rows as not checked in this task.

- [ ] **Step 4: Stop the server**

Stop the `discovery.web` process started in Step 2. No commit when no file changed. If a checklist row fails, fix only `frontend/style.css`, re-run `uv run --locked python -m unittest tests.test_spec_sheet_ui -v`, repeat the failed row, then commit:

```bash
git add frontend/style.css
git commit -m "$(cat <<'EOF'
fix: align spec-sheet css with the browser check

EOF
)"
```
