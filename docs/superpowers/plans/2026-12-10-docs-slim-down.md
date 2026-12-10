# Docs Slim-Down (DOC-6／DOC-7) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move internal planning／decision／evaluation docs into `docs/internal/`, rewrite the public docs index, and relocate the reconstruction／provenance note off the public surface (DOC-6 + DOC-7 only).

**Architecture:** Pure documentation relocate + index rewrite (design option 1). Use `git mv` so history is preserved; do not delete research content; do not rewrite SPEC／ARCHITECTURE body text beyond path fixes for links that would otherwise break. Historical `docs/superpowers/` plans／specs stay as contemporaneous snapshots unless a link is clearly treated as a live path.

**Tech Stack:** Markdown in-repo docs; `git mv`; verification via `rg`／path existence + `uv run python -m unittest discover -s tests` (docs-only; expect green with no code changes).

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-10-docs-slim-down-design.md` (approved)
- **Scope:** DOC-6 + DOC-7 **only** — do **not** do DOC-3 root README rewrite, DOC-8 version／status unification, OpenAPI／CONTRIBUTING／SECURITY, or large SPEC／ARCHITECTURE content cuts
- **Stay in `docs/`:** `README.md` (rewrite), `TRY.md`, `DEVELOPMENT.md`, `SPEC.md`, `ARCHITECTURE.md`, `DOMAIN_MODEL.md`, `AI_PROXY_PILOT_2026-12-06.md`, `images/`, `superpowers/`
- **`git mv` → `docs/internal/`:** `DESIGN_DECISIONS.md`, `IMPLEMENTATION_PLAN.md`, `ROADMAP.md`, `EVALUATION.md`, `QUESTION_PLANNER.md`, `PRODUCT_SCENARIOS.md`, `PILOT_CASES.md`, `evidence/`
- **Create:** `docs/internal/README.md`, `docs/internal/provenance.md` (former docs/README «Source and revision note»／DOC-7)
- Public `docs/README.md` and root `README.md` must **not** mention「原始位元組無法取得」、`could not be retrieved`、reconstruction disclaimer, or «Source and revision note»
- Do **not** force-edit all historical `docs/superpowers/` path strings; only minimal live-path fixes if clearly misleading
- Branch: `feat/docs-slim-down` (worktree already exists; tip includes design commit `42002ab`)
- Commit after each task; push／PR only when the human asks
- Tests: `uv run python -m unittest discover -s tests` (not pytest)

## File map

| Path | Responsibility |
|---|---|
| `docs/DESIGN_DECISIONS.md` → `docs/internal/DESIGN_DECISIONS.md` | Internal decision register |
| `docs/IMPLEMENTATION_PLAN.md` → `docs/internal/IMPLEMENTATION_PLAN.md` | Internal milestones／tasks |
| `docs/ROADMAP.md` → `docs/internal/ROADMAP.md` | Deferred phase design |
| `docs/EVALUATION.md` → `docs/internal/EVALUATION.md` | Experiment protocol |
| `docs/QUESTION_PLANNER.md` → `docs/internal/QUESTION_PLANNER.md` | Planner／reviewer research doc |
| `docs/PRODUCT_SCENARIOS.md` → `docs/internal/PRODUCT_SCENARIOS.md` | Synthetic scenarios |
| `docs/PILOT_CASES.md` → `docs/internal/PILOT_CASES.md` | Pilot shortlist／handoff notes |
| `docs/evidence/` → `docs/internal/evidence/` | Pilot evidence tree |
| `docs/internal/README.md` | Navigate internal package; not a product onboarding entry |
| `docs/internal/provenance.md` | DOC-7 reconstruction／source note (internal only) |
| `docs/README.md` | Public reading order + link to `internal/` |
| `docs/SPEC.md`, `docs/ARCHITECTURE.md`, `docs/AI_PROXY_PILOT_2026-12-06.md` | Fix relative links to moved files |
| Root `README.md` | No path changes expected (already points only at public docs); verify DOC-7 strings absent |
| Moved internal peers | Fix links that pointed at files still in `docs/` (`../SPEC.md` etc.) |

---

### Task 1: Create `docs/internal/` and `git mv` targets

**Files:**
- Create: `docs/internal/` (via first `git mv` destination)
- Move: the eight targets listed in Global Constraints

**Interfaces:**
- Produces: all internal docs／evidence under `docs/internal/`; old paths gone from `docs/` root

- [ ] **Step 1: Create destination and move files**

```bash
mkdir -p docs/internal
git mv docs/DESIGN_DECISIONS.md docs/internal/
git mv docs/IMPLEMENTATION_PLAN.md docs/internal/
git mv docs/ROADMAP.md docs/internal/
git mv docs/EVALUATION.md docs/internal/
git mv docs/QUESTION_PLANNER.md docs/internal/
git mv docs/PRODUCT_SCENARIOS.md docs/internal/
git mv docs/PILOT_CASES.md docs/internal/
git mv docs/evidence docs/internal/
```

- [ ] **Step 2: Verify layout**

```bash
ls docs/internal
test ! -e docs/DESIGN_DECISIONS.md
test ! -e docs/evidence
test -d docs/internal/evidence
test -f docs/SPEC.md && test -f docs/ARCHITECTURE.md && test -f docs/TRY.md
```

Expected: `docs/internal/` lists the seven `.md` files + `evidence/`; public contract files still at `docs/` root; no leftover move sources.

- [ ] **Step 3: Commit**

```bash
git add -A docs/
git commit -m "$(cat <<'EOF'
docs: git mv internal planning docs under docs/internal

EOF
)"
```

---

### Task 2: Add `docs/internal/README.md` and `provenance.md`

**Files:**
- Create: `docs/internal/README.md`
- Create: `docs/internal/provenance.md`

**Interfaces:**
- Consumes: original Source and revision note text from pre-move `docs/README.md` (still present until Task 3 rewrite; copy from git if needed: `git show HEAD:docs/README.md` after Task 1 the note is still in `docs/README.md`)
- Produces: navigable internal index + DOC-7 provenance home

- [ ] **Step 1: Write `docs/internal/provenance.md`**

Use this content (English body preserved from the former note; short bilingual header OK):

```markdown
# Provenance / 文件來源說明

Internal-only note (DOC-7). Not part of the public onboarding surface.

## Source and revision note

Four files (SPEC, ROADMAP, README, PRODUCT_SCENARIOS) were edited from accessible v1.0.0 original bytes. Six files (ARCHITECTURE, DOMAIN_MODEL, QUESTION_PLANNER, EVALUATION, IMPLEMENTATION_PLAN, DESIGN_DECISIONS) were reconstructed as revised specifications using the accessible v1.0.0 text because original archive/raw Project bytes could not be retrieved. The six are not byte-preserving diffs; retain v1.0.0 for comparison of fine-grained legacy details. No original files or external repository overwritten. Version changes, B+R name, initial three-call path, four-attempt cap and 3–5 user pilot are proposed planning choices, not measured results.
```

- [ ] **Step 2: Write `docs/internal/README.md`**

```markdown
# Internal docs

本目錄放**內部**規劃、決策、評估與研究導向文件，**不是**產品入門入口。

對外試用／部署／現行契約請從 [../README.md](../README.md)、[../TRY.md](../TRY.md)、[../DEVELOPMENT.md](../DEVELOPMENT.md)、[../SPEC.md](../SPEC.md) 開始。

## Contents

| Document | Responsibility |
|---|---|
| [DESIGN_DECISIONS.md](./DESIGN_DECISIONS.md) | Decision index, tradeoffs, unresolved choices |
| [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) | M0–M2 tasks and optional M3 |
| [ROADMAP.md](./ROADMAP.md) | Deferred phase gates and proposed product scope |
| [EVALUATION.md](./EVALUATION.md) | Experiments, metrics, and decisions |
| [QUESTION_PLANNER.md](./QUESTION_PLANNER.md) | Decision-guided actions, convergence Reviewer, optional filters |
| [PRODUCT_SCENARIOS.md](./PRODUCT_SCENARIOS.md) | Synthetic end-to-end examples; not evaluation fixtures |
| [PILOT_CASES.md](./PILOT_CASES.md) | Pilot shortlist and M0 handoff notes |
| [evidence/](./evidence/) | Pilot evidence trees (e.g. AI proxy pilot) |
| [provenance.md](./provenance.md) | Source／reconstruction note (DOC-7; not public) |
```

- [ ] **Step 3: Smoke-check files exist**

```bash
test -f docs/internal/README.md && test -f docs/internal/provenance.md
rg -n "could not be retrieved|Source and revision note" docs/internal/provenance.md
```

Expected: both files exist; provenance still contains the historical reconstruction wording (that is intentional **inside** internal).

- [ ] **Step 4: Commit**

```bash
git add docs/internal/README.md docs/internal/provenance.md
git commit -m "$(cat <<'EOF'
docs: add internal index and provenance note

EOF
)"
```

---

### Task 3: Rewrite public `docs/README.md` (DOC-6 + DOC-7)

**Files:**
- Modify: `docs/README.md` (full rewrite of reading order／remove Source note)

**Interfaces:**
- Consumes: public file set from design §3.1; link to `./internal/`
- Produces: one-screen public entry with no reconstruction disclaimer

- [ ] **Step 1: Replace `docs/README.md` with this content**

```markdown
# AI-Guided Requirement Discovery & Negotiation Platform

**Design package v1.1.0 · 2026-12-03 · Decision-guided discovery revision**

需求不是使用者提供給系統的一個既定輸入，而是使用者與 AI 共同探索後形成的結果。

目前 repo 已有單機瀏覽器 pilot，以及可用 Docker Compose 啟動的登入平台。
平台以 PostgreSQL 保存工作區、專案、探索場次和 RD 交接，並已實作
Enterprise Wiki、Project Wiki 與 Session Wiki。瀏覽器探索預設採 B，可設定使用 B+R。
M0 的代理評估用於工程迭代。正式 M2 配對評估、真人 RD 校準與真人 pilot 待完成。
試用方式見 [TRY.md](./TRY.md)，部署見 [DEVELOPMENT.md](./DEVELOPMENT.md)。

## Reading order

| Document | Version | Responsibility |
|---|---|---|
| [TRY.md](./TRY.md) | — | Local try / pilot usage notes |
| [DEVELOPMENT.md](./DEVELOPMENT.md) | — | Develop, test, deploy |
| [SPEC.md](./SPEC.md) | 0.4.3 | Product vision, scope, hypotheses and phase gates |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 0.4.3 | Execution, ownership and failure boundaries |
| [DOMAIN_MODEL.md](./DOMAIN_MODEL.md) | 0.2.3 | Semantic items, typed operations, evidence and invariants |
| [AI_PROXY_PILOT_2026-12-06.md](./AI_PROXY_PILOT_2026-12-06.md) | — | Public pilot report and limits |

內部規劃、決策、評估、研究導向文件與 provenance 見 [`internal/`](./internal/)。

## Release delta (v1.1.0)

- Reframe discovery as simulating the discussion process of experienced RD: help users form/reaffirm decisions with their own rationale; not fill a requirements form.
- B+R is product prototype: independent Discovery Reviewer judges value of another user-actionable discussion, then Question Planner responds. Normal completion requires latest convergence recommendation plus user confirmation. No fixed session length, no long-running graph, pause/export always allowed.
- A and B retained, B+R added separately; C/D optional, old semantic Reviewer renamed Turn Critic. Product benefit unproven; no new enterprise dependencies.
- Add early real-user pilot and independent RD next-action assessment; retain residual count primary and monitor decision ownership, action utility and stopping quality.
- The persistent RD handoff pilot establishes workspace, project and session ownership. The current platform includes workspace rules in Enterprise Wiki, project rules in Project Wiki and session evidence in Session Wiki.
```

Do **not** keep `## Source and revision note` or any「原始位元組無法取得」／`could not be retrieved` wording in this file.

- [ ] **Step 2: Verify DOC-7 on public index**

```bash
rg -n "Source and revision|could not be retrieved|原始位元組|無法取得|reconstructed as revised" docs/README.md README.md || true
rg -n "internal/" docs/README.md
```

Expected: first command prints nothing (no matches); second shows the `internal/` link.

- [ ] **Step 3: Commit**

```bash
git add docs/README.md
git commit -m "$(cat <<'EOF'
docs: slim public docs index and drop reconstruction note

EOF
)"
```

---

### Task 4: Fix live public-doc links to moved paths

**Files:**
- Modify: `docs/SPEC.md` (markdown links that targeted moved files)
- Modify: `docs/ARCHITECTURE.md` (same)
- Modify: `docs/AI_PROXY_PILOT_2026-12-06.md` (`./evidence/...` → `./internal/evidence/...`)
- Verify only: `README.md`, `docs/DOMAIN_MODEL.md`, `docs/DEVELOPMENT.md`, `docs/TRY.md` (expect no broken move-target links today)

**Interfaces:**
- Consumes: Task 1 new locations under `docs/internal/`
- Produces: resolvable relative links from public living docs

- [ ] **Step 1: Update `docs/SPEC.md` link targets**

Replace these exact link targets (keep visible text／anchor fragments):

| Old | New |
|---|---|
| `./IMPLEMENTATION_PLAN.md` | `./internal/IMPLEMENTATION_PLAN.md` |
| `./ROADMAP.md` | `./internal/ROADMAP.md` |
| `./QUESTION_PLANNER.md` | `./internal/QUESTION_PLANNER.md` |
| `./EVALUATION.md` | `./internal/EVALUATION.md` |
| `./DESIGN_DECISIONS.md` | `./internal/DESIGN_DECISIONS.md` |
| `./PRODUCT_SCENARIOS.md` | `./internal/PRODUCT_SCENARIOS.md` |

Concrete known lines (re-check with `rg` before edit; line numbers may drift):

- `[IMPLEMENTATION_PLAN.md §6](./IMPLEMENTATION_PLAN.md#6-next-milestone-persistent-rd-handoff-pilot)` → `./internal/IMPLEMENTATION_PLAN.md#...`
- `[ROADMAP.md](./ROADMAP.md)` and `[ROADMAP.md §3.1](./ROADMAP.md#31-scope-and-requirements-from-spec-54-fr-010--fr-011)` → `./internal/ROADMAP.md...`
- Companion table rows for QUESTION_PLANNER／EVALUATION／IMPLEMENTATION_PLAN／DESIGN_DECISIONS／ROADMAP／PRODUCT_SCENARIOS → `./internal/...`

Do **not** rewrite SPEC prose beyond link path updates.

- [ ] **Step 2: Update `docs/ARCHITECTURE.md` link targets**

| Old | New |
|---|---|
| `./QUESTION_PLANNER.md` | `./internal/QUESTION_PLANNER.md` |
| `./EVALUATION.md` | `./internal/EVALUATION.md` |
| `./ROADMAP.md` | `./internal/ROADMAP.md` |

Known spots: Authority line; deferred Wiki／checkpoints row; `ROADMAP §3.1` link; §1–3 authority sentence link.

- [ ] **Step 3: Update pilot evidence link**

In `docs/AI_PROXY_PILOT_2026-12-06.md`:

```markdown
[試驗資料](./internal/evidence/ai-proxy-pilot-2026-12-06/README.md)
```

- [ ] **Step 4: Confirm root README needs no path edits**

```bash
rg -n "docs/(DESIGN_DECISIONS|IMPLEMENTATION_PLAN|ROADMAP|EVALUATION|QUESTION_PLANNER|PRODUCT_SCENARIOS|PILOT_CASES|evidence)/" README.md || true
rg -n "could not be retrieved|原始位元組|無法取得|Source and revision" README.md || true
```

Expected: no matches. Root README already links `docs/TRY.md`, `docs/DEVELOPMENT.md`, `docs/AI_PROXY_PILOT_2026-12-06.md`, `docs/README.md` only — leave DOC-3 content alone.

- [ ] **Step 5: Grep remaining stale public links**

```bash
rg -n '\]\(\./(DESIGN_DECISIONS|IMPLEMENTATION_PLAN|ROADMAP|EVALUATION|QUESTION_PLANNER|PRODUCT_SCENARIOS|PILOT_CASES)(\.md|/)?' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/DEVELOPMENT.md docs/TRY.md docs/AI_PROXY_PILOT_2026-12-06.md docs/README.md
rg -n '\]\(\./evidence/' docs/AI_PROXY_PILOT_2026-12-06.md docs/SPEC.md docs/ARCHITECTURE.md docs/README.md || true
```

Expected: no matches (all move-target links from public files use `./internal/...`).

- [ ] **Step 6: Commit**

```bash
git add docs/SPEC.md docs/ARCHITECTURE.md docs/AI_PROXY_PILOT_2026-12-06.md
git commit -m "$(cat <<'EOF'
docs: retarget public links to docs/internal

EOF
)"
```

---

### Task 5: Fix cross-links inside `docs/internal/`

**Files:**
- Modify: `docs/internal/IMPLEMENTATION_PLAN.md`
- Modify: `docs/internal/ROADMAP.md`
- Modify: `docs/internal/EVALUATION.md`
- Modify: `docs/internal/QUESTION_PLANNER.md`
- Modify: `docs/internal/PRODUCT_SCENARIOS.md`
- Unchanged peers: links between co-moved files that already use `./PEER.md` stay valid

**Interfaces:**
- Consumes: public files remaining in `docs/`
- Produces: internal → public links via `../`; peer links stay `./`

- [ ] **Step 1: Retarget links that pointed at files still in `docs/`**

Apply these replacements **only in** `docs/internal/*.md` (not in provenance／README unless they appear):

| File | Old | New |
|---|---|---|
| `IMPLEMENTATION_PLAN.md` | `./SPEC.md` | `../SPEC.md` |
| `IMPLEMENTATION_PLAN.md` | `./AI_PROXY_PILOT_2026-12-06.md` | `../AI_PROXY_PILOT_2026-12-06.md` |
| `ROADMAP.md` | `./SPEC.md` | `../SPEC.md` |
| `EVALUATION.md` | `./SPEC.md` | `../SPEC.md` |
| `EVALUATION.md` | `./ARCHITECTURE.md` | `../ARCHITECTURE.md` |
| `EVALUATION.md` | `./DOMAIN_MODEL.md` | `../DOMAIN_MODEL.md` |
| `QUESTION_PLANNER.md` | `./SPEC.md` | `../SPEC.md` |
| `QUESTION_PLANNER.md` | `./ARCHITECTURE.md` | `../ARCHITECTURE.md` |
| `QUESTION_PLANNER.md` | `./DOMAIN_MODEL.md` | `../DOMAIN_MODEL.md` |
| `PRODUCT_SCENARIOS.md` | `./SPEC.md` | `../SPEC.md` |

Peer links that remain valid after the move (do **not** change):

- `IMPLEMENTATION_PLAN.md` → `./EVALUATION.md`, `./PILOT_CASES.md`, `./ROADMAP.md`
- `EVALUATION.md` → `./QUESTION_PLANNER.md`, `./PILOT_CASES.md`
- `PRODUCT_SCENARIOS.md` → `./ROADMAP.md`, `./EVALUATION.md`
- `PILOT_CASES.md` → `./EVALUATION.md`

- [ ] **Step 2: Verify no stale `./SPEC.md`-style escapes from internal**

```bash
rg -n '\]\(\./(SPEC|ARCHITECTURE|DOMAIN_MODEL|TRY|DEVELOPMENT|AI_PROXY_PILOT_2026-12-06)\.md' docs/internal/*.md || true
rg -n '\]\(\.\./(SPEC|ARCHITECTURE|DOMAIN_MODEL|AI_PROXY_PILOT_2026-12-06)\.md' docs/internal/*.md
```

Expected: first command empty; second shows the retargeted public links.

- [ ] **Step 3: Commit**

```bash
git add docs/internal/*.md
git commit -m "$(cat <<'EOF'
docs: fix internal cross-links after relocate

EOF
)"
```

---

### Task 6: Verification against design §5／§7 + unittest

**Files:**
- Modify: none required if checks pass; optional minimal superpowers path note only if a **live** misleading link is found (default: skip)

**Interfaces:**
- Produces: evidence that DOC-6／DOC-7 checklist is green

- [ ] **Step 1: Layout checklist**

```bash
test -f docs/internal/README.md
test -f docs/internal/provenance.md
for f in DESIGN_DECISIONS IMPLEMENTATION_PLAN ROADMAP EVALUATION QUESTION_PLANNER PRODUCT_SCENARIOS PILOT_CASES; do
  test -f "docs/internal/$f.md"
  test ! -e "docs/$f.md"
done
test -d docs/internal/evidence
test ! -e docs/evidence
test -f docs/SPEC.md && test -f docs/ARCHITECTURE.md && test -f docs/DOMAIN_MODEL.md
test -f docs/TRY.md && test -f docs/DEVELOPMENT.md && test -f docs/AI_PROXY_PILOT_2026-12-06.md
test -d docs/images && test -d docs/superpowers
```

Expected: all `test` commands succeed (exit 0).

- [ ] **Step 2: DOC-7 public surface clean**

```bash
rg -n "Source and revision|could not be retrieved|原始位元組|無法取得|reconstructed as revised specifications" README.md docs/README.md docs/TRY.md docs/DEVELOPMENT.md docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/AI_PROXY_PILOT_2026-12-06.md || true
```

Expected: no matches on the public surface. (`docs/internal/provenance.md` **may** still match — that is required.)

- [ ] **Step 3: Link resolution spot-checks**

```bash
python - <<'PY'
from pathlib import Path
checks = [
    Path("docs/README.md"),
    Path("docs/internal/README.md"),
    Path("docs/SPEC.md"),
    Path("docs/ARCHITECTURE.md"),
    Path("docs/AI_PROXY_PILOT_2026-12-06.md"),
    Path("docs/internal/IMPLEMENTATION_PLAN.md"),
    Path("docs/internal/EVALUATION.md"),
    Path("docs/internal/QUESTION_PLANNER.md"),
    Path("docs/internal/PRODUCT_SCENARIOS.md"),
    Path("docs/internal/ROADMAP.md"),
]
import re
pat = re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")
missing = []
for doc in checks:
    text = doc.read_text(encoding="utf-8")
    for m in pat.finditer(text):
        target = m.group(1)
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (doc.parent / target).resolve()
        if not resolved.exists():
            missing.append(f"{doc}: {target} -> {resolved}")
if missing:
    raise SystemExit("\n".join(missing))
print("OK: sampled markdown relative links resolve")
PY
```

Expected: `OK: sampled markdown relative links resolve`

- [ ] **Step 4: Regression tests**

```bash
uv run python -m unittest discover -s tests
```

Expected: suite passes (docs-only change; no code behavior change).

- [ ] **Step 5: Scope guard (must remain true)**

Confirm **not** done in this branch:

- No DOC-3 wholesale rewrite of root `README.md` product narrative
- No DOC-8 mass version／status badge unification
- No large deletion of SPEC／ARCHITECTURE body sections
- No forced rewrite of all `docs/superpowers/**` historical paths

```bash
git log --oneline origin/main..HEAD
git diff --stat origin/main...HEAD
```

- [ ] **Step 6: Commit only if a tiny verification note／checklist edit was needed; otherwise skip**

If Step 3–4 required a one-line link fix, commit that fix:

```bash
git add -A
git status
git commit -m "$(cat <<'EOF'
docs: finish DOC-6/DOC-7 link verification fixes

EOF
)"
```

If everything already green with no further edits, do not create an empty commit.

---

## Self-review (author)

1. **Spec coverage:** design §3.1 stay-set, §3.2 moves, §3.3 new files, §4.1–4.4 links, §5 verification, §7 checklist → Tasks 1–6.
2. **Placeholders:** none; move commands, file bodies, link tables, and exact verification commands are concrete.
3. **Consistency:** public links use `./internal/...`; internal→public uses `../...`; co-moved peers keep `./...`.

## Out of scope reminders for implementers

- Do not open follow-on DOC-3／DOC-8 work «while you are here».
- Do not delete `docs/internal/evidence/` contents.
- Do not rewrite SPEC／ARCHITECTURE narrative; path-only edits.
