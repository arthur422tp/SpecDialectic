# Docs Version／Status Header Unification (DOC-8) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify design-doc front-matter field names and `Doc status` vocabulary across public and internal design docs without bumping version numbers or rewriting body text.

**Architecture:** Replace each target file’s header bullets with the shared template from the DOC-8 spec (`Document version`, `Design package`, `Doc status`, `Last updated`, plus `Authority`／`Scope` when present). Keep existing version digits. Align `docs/README.md` package line and reading-order column name. Verify with `rg` assertions; run unittest for no-behavior change.

**Tech Stack:** Markdown；驗證用 `rg`；迴歸用 `uv run python -m unittest discover -s tests`（專案預設 unittest，非 pytest）。

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-11-docs-version-status-design.md`
- **範圍僅 DOC-8 表頭／索引**；不 bump 版號；不重寫正文；不做 OpenAPI／DOC-9／TRY／DEVELOPMENT 表頭／`question_events`
- `Doc status` 只用：`active-contract`｜`planning-record`｜`deferred`｜`protocol`
- `Last updated` 本批一律 `2026-12-11`
- `Design package` 一律保留 `v1.1.0`（括號說明可縮短）
- 決策表／SPEC 內 `accepted`／`experimental`／`deferred` **不動**（內容狀態 ≠ 文件表頭）
- 純文件變更；行為不變
- Branch／worktree：`feat/docs-version-status` at `/Users/arthuryu/requirments_asking/.worktrees/feat/docs-version-status`
- Commit after each task；push／PR 僅在使用者要求時

## File map

| File | Responsibility |
|---|---|
| `docs/SPEC.md` | 對外契約表頭 → `active-contract` |
| `docs/ARCHITECTURE.md` | 對外契約表頭 → `active-contract` |
| `docs/DOMAIN_MODEL.md` | 對外契約表頭 → `active-contract` |
| `docs/internal/DESIGN_DECISIONS.md` | 內部紀錄表頭 → `planning-record` |
| `docs/internal/IMPLEMENTATION_PLAN.md` | 內部紀錄表頭 → `planning-record` |
| `docs/internal/ROADMAP.md` | 延後設計表頭 → `deferred` |
| `docs/internal/EVALUATION.md` | 協議表頭 → `protocol` |
| `docs/internal/QUESTION_PLANNER.md` | 協議表頭 → `protocol`（`Dependencies` → `Authority`） |
| `docs/README.md` | 套件行＋閱讀表 `Document version` 欄名 |
| `docs/superpowers/specs/2026-12-11-docs-version-status-design.md` | 完成檢查勾選（最後一 task） |

---

### Task 1: 對外契約表頭（SPEC／ARCHITECTURE／DOMAIN_MODEL）

**Files:**
- Modify: `docs/SPEC.md`（僅標題下表頭 bullets）
- Modify: `docs/ARCHITECTURE.md`（僅表頭）
- Modify: `docs/DOMAIN_MODEL.md`（僅表頭）

**Interfaces:**
- Produces: 三檔表頭使用 `Document version`／`Design package`／`Doc status: active-contract`／`Last updated: 2026-12-11`
- Consumes: 無

- [ ] **Step 1: 改 `docs/SPEC.md` 表頭**

把標題後表頭替換為：

```markdown
- **Document version:** 0.4.3
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `active-contract` — experiment-first specification
- **Project type:** Side project（是否開源尚未決定）
- **Last updated:** 2026-12-11
- **Current implementation scope:** P0a only
- **Previous version:** SPEC v0.4.2
```

勿改 `## 0. Implementation scope` 之後正文，含 `| Status | Meaning |` 決策狀態表。

- [ ] **Step 2: 改 `docs/ARCHITECTURE.md` 表頭**

```markdown
- **Document version:** 0.4.3
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `active-contract` — experiment-first architecture
- **Last updated:** 2026-12-11
- **Scope:** P0a only; supersedes v0.4.2
- **Authority:** [SPEC.md](./SPEC.md) v0.4.3; domain contracts in [DOMAIN_MODEL.md](./DOMAIN_MODEL.md), decision policy in [QUESTION_PLANNER.md](./internal/QUESTION_PLANNER.md), experiment protocol in [EVALUATION.md](./internal/EVALUATION.md).
```

勿改 `## 0. Architecture decisions` 之後內容。

- [ ] **Step 3: 改 `docs/DOMAIN_MODEL.md` 表頭**

```markdown
- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `active-contract`
- **Last updated:** 2026-12-11
- **Scope:** P0a only
- **Authority:** [SPEC.md](./SPEC.md) v0.4.3; [ARCHITECTURE.md](./ARCHITECTURE.md) v0.4.3. Supersedes v0.2.2.
```

- [ ] **Step 4: 驗證三檔表頭**

```bash
rg -n '^\- \*\*(Document version|Design package|Doc status|Last updated)\*\*:' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md
rg -n '^\- \*\*(Version|Design release|Status|Date)\*\*:' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md || true
rg -n 'Doc status:\*\* `active-contract`' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md
rg -n 'Document version:\*\* 0\.4\.3' docs/SPEC.md docs/ARCHITECTURE.md
rg -n 'Document version:\*\* 0\.2\.3' docs/DOMAIN_MODEL.md
```

Expected: 新欄位有命中；舊主標籤 `Version`／`Design release`／散文 `Status`／`Date` 在表頭不再出現（SPEC 正文 Status 表可仍在）；三檔皆 `active-contract`；版號數字未變。

- [ ] **Step 5: Commit**

```bash
git add docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md
git commit -m "$(cat <<'EOF'
docs: align public contract headers for DOC-8

Use the shared Document version / Design package / Doc status template on SPEC, ARCHITECTURE, and DOMAIN_MODEL without bumping version numbers.
EOF
)"
```

---

### Task 2: 內部 planning-record／deferred 表頭

**Files:**
- Modify: `docs/internal/DESIGN_DECISIONS.md`（僅表頭）
- Modify: `docs/internal/IMPLEMENTATION_PLAN.md`（僅表頭）
- Modify: `docs/internal/ROADMAP.md`（僅表頭）

**Interfaces:**
- Consumes: Task 1 欄位命名慣例
- Produces: 三檔表頭對齊；status 為 `planning-record` 或 `deferred`

- [ ] **Step 1: 改 `docs/internal/DESIGN_DECISIONS.md` 表頭**

```markdown
- **Document version:** 1.1.0
- **Design package:** v1.1.0
- **Doc status:** `planning-record` — not empirical findings
- **Last updated:** 2026-12-11
- **Authority:** linked documents define contracts.
```

勿改 `## 1. Decision register` 表格列。

- [ ] **Step 2: 改 `docs/internal/IMPLEMENTATION_PLAN.md` 表頭**

```markdown
- **Document version:** 1.1.0
- **Design package:** v1.1.0
- **Doc status:** `planning-record` — M1 prototype implemented; human validation deferred
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) §10–11; [EVALUATION.md](./EVALUATION.md) controls protocol.
```

- [ ] **Step 3: 改 `docs/internal/ROADMAP.md` 表頭**

```markdown
- **Document version:** 0.1.2
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `deferred` — not a backlog
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) v0.4.3 定義階段範圍與啟動條件（§10.2）；本文件保存 P0b 以後的設計內容
```

- [ ] **Step 4: 驗證**

```bash
rg -n 'Doc status:\*\* `planning-record`' docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md
rg -n 'Doc status:\*\* `deferred`' docs/internal/ROADMAP.md
rg -n '^\- \*\*(Version|Design release|Status|Date)\*\*:' docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md || true
rg -n 'Document version:\*\* (1\.1\.0|0\.1\.2)' docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md
```

Expected: 新 status 正確；舊表頭主標籤不再出現；版號未變。

- [ ] **Step 5: Commit**

```bash
git add docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md
git commit -m "$(cat <<'EOF'
docs: align internal planning headers for DOC-8

Normalize DESIGN_DECISIONS, IMPLEMENTATION_PLAN, and ROADMAP front matter to the shared template and Doc status vocabulary.
EOF
)"
```

---

### Task 3: 內部 protocol 表頭（EVALUATION／QUESTION_PLANNER）

**Files:**
- Modify: `docs/internal/EVALUATION.md`（僅表頭）
- Modify: `docs/internal/QUESTION_PLANNER.md`（僅表頭；`Dependencies` → `Authority`）

**Interfaces:**
- Consumes: 共用模板
- Produces: 兩檔 `Doc status: protocol`

- [ ] **Step 1: 改 `docs/internal/EVALUATION.md` 表頭**

```markdown
- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `protocol` — formal experiment protocol; exploratory results recorded
- **Last updated:** 2026-12-11
- **Authority:** Experiment protocol and metrics. [SPEC.md](../SPEC.md) v0.4.3 controls scope; [ARCHITECTURE.md](../ARCHITECTURE.md), [DOMAIN_MODEL.md](../DOMAIN_MODEL.md), [QUESTION_PLANNER.md](./QUESTION_PLANNER.md) define contracts.
```

- [ ] **Step 2: 改 `docs/internal/QUESTION_PLANNER.md` 表頭**

```markdown
- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `protocol` — direct B and convergence-guided B+R; C/D optional
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) v0.4.3; [ARCHITECTURE.md](../ARCHITECTURE.md) v0.4.3; [DOMAIN_MODEL.md](../DOMAIN_MODEL.md) v0.2.3
```

注意：原欄位名是 `Dependencies`，本批改為 `Authority`（連結內容不變）。

- [ ] **Step 3: 驗證**

```bash
rg -n 'Doc status:\*\* `protocol`' docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md
rg -n '^\- \*\*Dependencies\*\*:' docs/internal/QUESTION_PLANNER.md || true
rg -n '^\- \*\*(Version|Design release|Status|Date)\*\*:' docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md || true
rg -n 'Document version:\*\* 0\.2\.3' docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md
```

Expected: 兩檔 `protocol`；QUESTION_PLANNER 無 `Dependencies` 表頭；舊主標籤不在表頭；版號 `0.2.3`。

- [ ] **Step 4: Commit**

```bash
git add docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md
git commit -m "$(cat <<'EOF'
docs: align evaluation and planner headers for DOC-8

Move EVALUATION and QUESTION_PLANNER onto Doc status protocol and rename Dependencies to Authority on the planner.
EOF
)"
```

---

### Task 4: `docs/README.md` 索引對齊

**Files:**
- Modify: `docs/README.md`（頂部套件行＋Reading order 表頭欄名）

**Interfaces:**
- Consumes: 各檔 Document version 數字（不改數字）
- Produces: 索引用語與表頭模板一致

- [ ] **Step 1: 改頂部套件行**

將：

```markdown
**Design package v1.1.0 · 2026-12-03 · Decision-guided discovery revision**
```

改為：

```markdown
**Design package:** v1.1.0 · **Last updated:** 2026-12-11 · Decision-guided discovery revision
```

- [ ] **Step 2: 改 Reading order 欄名**

將表頭：

```markdown
| Document | Version | Responsibility |
```

改為：

```markdown
| Document | Document version | Responsibility |
```

列內數字保持 `0.4.3`／`0.2.3`／`—` 不變。

- [ ] **Step 3: 驗證**

```bash
rg -n 'Design package:\*\* v1\.1\.0' docs/README.md
rg -n 'Last updated:\*\* 2026-12-11' docs/README.md
rg -n 'Document version' docs/README.md
rg -n '^\| Document \| Version \|' docs/README.md || true
```

Expected: 新套件行與 `Document version` 欄名存在；舊 `| Document | Version |` 表頭不存在。

- [ ] **Step 4: Commit**

```bash
git add docs/README.md
git commit -m "$(cat <<'EOF'
docs: align docs index wording with DOC-8 headers

Update the design package line and rename the reading-order Version column to Document version.
EOF
)"
```

---

### Task 5: 全量驗證與設計檢查勾選

**Files:**
- Modify: `docs/superpowers/specs/2026-12-11-docs-version-status-design.md`（§6 完成檢查改為 `[x]`；可把狀態改為「設計已核准，實作完成」）

**Interfaces:**
- Consumes: Task 1–4 結果
- Produces: 驗收通過紀錄

- [ ] **Step 1: 表頭一致性掃描**

```bash
rg -n '^\- \*\*Doc status\*\*:' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md
rg -n 'Doc status:\*\* `(active-contract|planning-record|deferred|protocol)`' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/internal/*.md
# 舊表頭主標籤不應再出現在這八個設計檔的 bullet 表頭
rg -n '^\- \*\*(Version|Design release|Status|Date|Dependencies)\*\*:' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md || true
```

Expected: 八檔皆有 `Doc status`；值只在詞表內；舊主標籤 bullets 無命中。

- [ ] **Step 2: 版號未 bump**

```bash
rg -n 'Document version:\*\* 0\.4\.3' docs/SPEC.md docs/ARCHITECTURE.md
rg -n 'Document version:\*\* 0\.2\.3' docs/DOMAIN_MODEL.md docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md
rg -n 'Document version:\*\* 1\.1\.0' docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md
rg -n 'Document version:\*\* 0\.1\.2' docs/internal/ROADMAP.md
rg -n 'Design package:\*\* v1\.1\.0' docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/internal/DESIGN_DECISIONS.md docs/internal/IMPLEMENTATION_PLAN.md docs/internal/ROADMAP.md docs/internal/EVALUATION.md docs/internal/QUESTION_PLANNER.md docs/README.md
```

Expected: 全部命中既有數字。

- [ ] **Step 3: 確認未越界**

```bash
# TRY／DEVELOPMENT 不應被加完整 DOC-8 表頭模板
rg -n 'Doc status:' docs/TRY.md docs/DEVELOPMENT.md || true
# 不應出現 OpenAPI／question_events 本批改動（僅確認本 branch diff 範圍）
git diff origin/main --stat
```

Expected: TRY／DEVELOPMENT 無 `Doc status`；diff 僅文件表頭／README／本 plan／spec。

- [ ] **Step 4: unittest 迴歸**

```bash
uv run python -m unittest discover -s tests
```

Expected: `OK`（允許既有 skipped）。

- [ ] **Step 5: 勾選設計完成檢查**

在 `docs/superpowers/specs/2026-12-11-docs-version-status-design.md`：

- 將開頭 **狀態** 改為：`設計已核准，實作完成`
- §6 三項改為 `[x]`

- [ ] **Step 6: Commit**

```bash
git add docs/superpowers/specs/2026-12-11-docs-version-status-design.md
git commit -m "$(cat <<'EOF'
docs: mark DOC-8 header unification complete

Record verification against the shared template and Doc status vocabulary.
EOF
)"
```

---

## Spec coverage（self-review）

| Spec 項 | Task |
|---|---|
| §1 對外四檔（含 README） | Task 1、4 |
| §1 內部五檔 | Task 2、3 |
| §2 表頭模板／欄位更名 | Task 1–3 |
| §3 Doc status 詞表 | Task 1–3、5 |
| §4 逐檔對齊／QUESTION_PLANNER Dependencies→Authority | Task 1–3 |
| §4 docs/README 套件行＋Document version 欄 | Task 4 |
| §5 驗證／未 bump／unittest | Task 5 |
| 刻意不做項 | Global Constraints＋Task 5 Step 3 |

無 TBD／TODO placeholder；版號與欄位名在各 task 一致。
