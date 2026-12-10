# Docs Slim-Down (DOC-6／DOC-7) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把內部決策／里程碑／評估／研究導向文件搬到 `docs/internal/`，並從對外表面移除「原始位元組無法取得／重建」說明（DOC-6 + DOC-7）。

**Architecture:** 採搬遷＋索引重寫（方案 1）：`git mv` 保留歷史，重寫 `docs/README.md`，新建 `docs/internal/README.md` 與 `provenance.md`，並修正根 README／對外活文件／internal 內的路徑連結。不改程式、migration、API。

**Tech Stack:** Git、Markdown；驗證用 `rg` 連結檢查與 `uv run python -m unittest discover -s tests`（專案預設 unittest，非 pytest）。

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-10-docs-slim-down-design.md`
- **範圍僅 DOC-6 + DOC-7**；不做 DOC-3 根 README 大改、DOC-8、砍 SPEC／ARCHITECTURE 正文、OpenAPI
- 作法：`git mv` + 索引重寫；**不刪**研究內容
- 留在 `docs/`：`README`、`TRY`、`DEVELOPMENT`、`SPEC`、`ARCHITECTURE`、`DOMAIN_MODEL`、`AI_PROXY_PILOT_2026-12-06`、`images/`、`superpowers/`
- 移入 `docs/internal/`：`DESIGN_DECISIONS`、`IMPLEMENTATION_PLAN`、`ROADMAP`、`EVALUATION`、`QUESTION_PLANNER`、`PRODUCT_SCENARIOS`、`PILOT_CASES`、`evidence/`
- 新建：`docs/internal/README.md`、`docs/internal/provenance.md`
- `docs/superpowers/` 歷史 plan／spec：**不強制全文改路徑**；僅最小必要修補
- 純文件變更；行為不變
- Branch／worktree：`feat/docs-slim-down` at `/Users/arthuryu/requirments_asking/.worktrees/feat/docs-slim-down`
- Commit after each task；push／PR 僅在使用者要求時

## File map

| File | Responsibility |
|---|---|
| `docs/DESIGN_DECISIONS.md` → `docs/internal/DESIGN_DECISIONS.md` | 決策索引（內部） |
| `docs/IMPLEMENTATION_PLAN.md` → `docs/internal/IMPLEMENTATION_PLAN.md` | 里程碑任務（內部） |
| `docs/ROADMAP.md` → `docs/internal/ROADMAP.md` | 延後設計（內部） |
| `docs/EVALUATION.md` → `docs/internal/EVALUATION.md` | 評估協議（內部） |
| `docs/QUESTION_PLANNER.md` → `docs/internal/QUESTION_PLANNER.md` | 討論策略（內部） |
| `docs/PRODUCT_SCENARIOS.md` → `docs/internal/PRODUCT_SCENARIOS.md` | 合成情境（內部） |
| `docs/PILOT_CASES.md` → `docs/internal/PILOT_CASES.md` | pilot 案例（內部） |
| `docs/evidence/` → `docs/internal/evidence/` | 試驗資料（內部） |
| `docs/internal/README.md` | internal 目錄導航 |
| `docs/internal/provenance.md` | DOC-7 來源／重建說明（原 docs/README Source note） |
| `docs/README.md` | 對外索引：僅 §3.1 活文件 + 連到 internal |
| `README.md` | 根入口；若有指向已搬檔的連結則改路徑 |
| `docs/SPEC.md`、`ARCHITECTURE.md`、`DOMAIN_MODEL.md`、`AI_PROXY_PILOT_2026-12-06.md` | 對外活文件內指向已搬檔的相對連結 |
| `docs/internal/*`（已搬檔） | 互指與指回對外契約檔的相對路徑 |

---

### Task 1: `git mv` 內部檔進 `docs/internal/`

**Files:**
- Create (via git mv): `docs/internal/` 目錄與下列路徑
- Move: `docs/DESIGN_DECISIONS.md` → `docs/internal/DESIGN_DECISIONS.md`
- Move: `docs/IMPLEMENTATION_PLAN.md` → `docs/internal/IMPLEMENTATION_PLAN.md`
- Move: `docs/ROADMAP.md` → `docs/internal/ROADMAP.md`
- Move: `docs/EVALUATION.md` → `docs/internal/EVALUATION.md`
- Move: `docs/QUESTION_PLANNER.md` → `docs/internal/QUESTION_PLANNER.md`
- Move: `docs/PRODUCT_SCENARIOS.md` → `docs/internal/PRODUCT_SCENARIOS.md`
- Move: `docs/PILOT_CASES.md` → `docs/internal/PILOT_CASES.md`
- Move: `docs/evidence/` → `docs/internal/evidence/`

**Interfaces:**
- Produces: 上述檔案位於 `docs/internal/`；`docs/` 根不再有這些路徑
- Consumes: 無

- [ ] **Step 1: 建立目錄並 `git mv`**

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

- [ ] **Step 2: 確認搬遷結果**

```bash
ls docs/internal/
test ! -e docs/DESIGN_DECISIONS.md
test ! -e docs/evidence
test -d docs/internal/evidence/ai-proxy-pilot-2026-12-06
```

Expected: `docs/internal/` 含七個 `.md` 與 `evidence/`；舊路徑不存在。

- [ ] **Step 3: Commit**

```bash
git add -A docs/
git commit -m "$(cat <<'EOF'
docs: move internal planning docs under docs/internal

EOF
)"
```

---

### Task 2: 新建 `docs/internal/README.md` 與 `provenance.md`

**Files:**
- Create: `docs/internal/README.md`
- Create: `docs/internal/provenance.md`

**Interfaces:**
- Consumes: Task 1 已搬檔列表；原 `docs/README.md`「Source and revision note」全文
- Produces: internal 可導航；DOC-7 內容有正式歸宿

- [ ] **Step 1: 寫 `docs/internal/README.md`**

完整內容：

```markdown
# Internal documents

此目錄存放**內部**規劃、決策、評估與研究導向材料，**不是**產品入門文件。

新讀者請先看：

- 試用：[../TRY.md](../TRY.md)
- 開發與部署：[../DEVELOPMENT.md](../DEVELOPMENT.md)
- 對外設計索引：[../README.md](../README.md)
- 契約：[../SPEC.md](../SPEC.md)、[../ARCHITECTURE.md](../ARCHITECTURE.md)、[../DOMAIN_MODEL.md](../DOMAIN_MODEL.md)

## Contents

| Document | Responsibility |
|---|---|
| [DESIGN_DECISIONS.md](./DESIGN_DECISIONS.md) | Decision index, tradeoffs and unresolved choices |
| [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) | M0–M2 tasks and optional M3 |
| [ROADMAP.md](./ROADMAP.md) | Deferred phase design (P0b+) |
| [EVALUATION.md](./EVALUATION.md) | Experiments, metrics and decisions |
| [QUESTION_PLANNER.md](./QUESTION_PLANNER.md) | Decision-guided actions, convergence Reviewer, optional filters |
| [PRODUCT_SCENARIOS.md](./PRODUCT_SCENARIOS.md) | Synthetic end-to-end examples; not evaluation fixtures |
| [PILOT_CASES.md](./PILOT_CASES.md) | Pilot shortlist and M0 handoff notes |
| [evidence/](./evidence/) | Retained pilot／evaluation artifacts |
| [provenance.md](./provenance.md) | Source／revision note for reconstructed design docs (DOC-7) |
```

- [ ] **Step 2: 寫 `docs/internal/provenance.md`**

把原 `docs/README.md`「Source and revision note」整段搬過來（等價中英皆可；至少保留原英文事實）。完整內容：

```markdown
# Source and revision note

Four files (SPEC, ROADMAP, README, PRODUCT_SCENARIOS) were edited from accessible v1.0.0 original bytes. Six files (ARCHITECTURE, DOMAIN_MODEL, QUESTION_PLANNER, EVALUATION, IMPLEMENTATION_PLAN, DESIGN_DECISIONS) were reconstructed as revised specifications using the accessible v1.0.0 text because original archive/raw Project bytes could not be retrieved. The six are not byte-preserving diffs; retain v1.0.0 for comparison of fine-grained legacy details. No original files or external repository overwritten. Version changes, B+R name, initial three-call path, four-attempt cap and 3–5 user pilot are proposed planning choices, not measured results.

此說明僅供內部追溯；對外產品入口不再展示重建免責。
```

- [ ] **Step 3: Commit**

```bash
git add docs/internal/README.md docs/internal/provenance.md
git commit -m "$(cat <<'EOF'
docs: add internal index and provenance note

EOF
)"
```

---

### Task 3: 重寫對外 `docs/README.md`（DOC-7）

**Files:**
- Modify: `docs/README.md`（整份重寫閱讀順序；刪除 Source and revision note）

**Interfaces:**
- Consumes: Task 2 的 `internal/` 入口
- Produces: 對外一屏可讀索引；無重建免責

- [ ] **Step 1: 以以下內容覆寫 `docs/README.md`**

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
| [SPEC.md](./SPEC.md) | 0.4.3 | Product vision, scope, hypotheses and phase gates |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 0.4.3 | Execution, ownership and failure boundaries |
| [DOMAIN_MODEL.md](./DOMAIN_MODEL.md) | 0.2.3 | Semantic items, typed operations, evidence and invariants |
| [TRY.md](./TRY.md) | — | Local try notes |
| [DEVELOPMENT.md](./DEVELOPMENT.md) | — | Development, tests and deployment |
| [AI_PROXY_PILOT_2026-12-06.md](./AI_PROXY_PILOT_2026-12-06.md) | — | Public pilot report |

內部規劃、決策、評估與研究材料見 [`internal/`](./internal/)。

## Release delta (v1.1.0)

- Reframe discovery as simulating the discussion process of experienced RD: help users form/reaffirm decisions with their own rationale; not fill a requirements form.
- B+R is product prototype: independent Discovery Reviewer judges value of another user-actionable discussion, then Question Planner responds. Normal completion requires latest convergence recommendation plus user confirmation. No fixed session length, no long-running graph, pause/export always allowed.
- A and B retained, B+R added separately; C/D optional, old semantic Reviewer renamed Turn Critic. Product benefit unproven; no new enterprise dependencies.
- Add early real-user pilot and independent RD next-action assessment; retain residual count primary and monitor decision ownership, action utility and stopping quality.
- The persistent RD handoff pilot establishes workspace, project and session ownership. The current platform includes workspace rules in Enterprise Wiki, project rules in Project Wiki and session evidence in Session Wiki.
```

注意：**不得**保留 `## Source and revision note` 或任何「原始位元組無法取得／重建」措辭。

- [ ] **Step 2: 驗證 DOC-7**

```bash
rg -n "原始位元組|could not be retrieved|byte-preserving|Source and revision" docs/README.md README.md
```

Expected: **無匹配**（provenance 只在 `docs/internal/provenance.md`）。

- [ ] **Step 3: Commit**

```bash
git add docs/README.md
git commit -m "$(cat <<'EOF'
docs: rewrite public docs index without provenance note

EOF
)"
```

---

### Task 4: 更新對外活文件與根 README 連結

**Files:**
- Modify: `docs/SPEC.md`（Companion／Related 表格與 markdown 連結改指向 `./internal/...`）
- Modify: `docs/ARCHITECTURE.md`（Authority／deferred 連結改 `./internal/...`）
- Modify: `docs/AI_PROXY_PILOT_2026-12-06.md`（`./evidence/...` → `./internal/evidence/...`）
- Modify: `README.md`（僅在有指向已搬檔時改路徑；目前應維持 TRY／DEVELOPMENT／試驗報告／`docs/README`）
- Modify if needed: `docs/DOMAIN_MODEL.md`、`docs/TRY.md`、`docs/DEVELOPMENT.md`（若有 markdown 連結指向已搬檔）

**Interfaces:**
- Consumes: Task 1 新路徑
- Produces: 對外活文件連結可解析到 `docs/internal/...`

- [ ] **Step 1: 更新 `docs/SPEC.md` 中的 markdown 連結**

將下列形式改為 `internal/` 前綴（保留 anchor）：

| 舊 | 新 |
|---|---|
| `./IMPLEMENTATION_PLAN.md` | `./internal/IMPLEMENTATION_PLAN.md` |
| `./ROADMAP.md` | `./internal/ROADMAP.md` |
| `./QUESTION_PLANNER.md` | `./internal/QUESTION_PLANNER.md` |
| `./EVALUATION.md` | `./internal/EVALUATION.md` |
| `./DESIGN_DECISIONS.md` | `./internal/DESIGN_DECISIONS.md` |
| `./PRODUCT_SCENARIOS.md` | `./internal/PRODUCT_SCENARIOS.md` |

純文字提到檔名（如「見 ROADMAP §1.2」）可保留；**必須**修正實際 `](...)` 連結。

可用：

```bash
# 在 docs/SPEC.md 內把上述相對連結改到 ./internal/
rg -n '\]\(\./(IMPLEMENTATION_PLAN|ROADMAP|QUESTION_PLANNER|EVALUATION|DESIGN_DECISIONS|PRODUCT_SCENARIOS)\.md' docs/SPEC.md
```

Expected after edit: 上述 pattern **無匹配**（應改成 `./internal/...`）。

- [ ] **Step 2: 更新 `docs/ARCHITECTURE.md`**

同樣把 `](./QUESTION_PLANNER.md)`、`](./EVALUATION.md)`、`](./ROADMAP.md)`（含 anchor）改為 `./internal/...`。

```bash
rg -n '\]\(\./(QUESTION_PLANNER|EVALUATION|ROADMAP)\.md' docs/ARCHITECTURE.md
```

Expected after edit: 無匹配。

- [ ] **Step 3: 更新 `docs/AI_PROXY_PILOT_2026-12-06.md`**

將：

```markdown
[試驗資料](./evidence/ai-proxy-pilot-2026-12-06/README.md)
```

改為：

```markdown
[試驗資料](./internal/evidence/ai-proxy-pilot-2026-12-06/README.md)
```

- [ ] **Step 4: 檢查根 `README.md` 與其餘對外活文件**

```bash
rg -n '\]\(\./(DESIGN_DECISIONS|IMPLEMENTATION_PLAN|ROADMAP|EVALUATION|QUESTION_PLANNER|PRODUCT_SCENARIOS|PILOT_CASES)\.md|\]\(\./evidence/' \
  README.md docs/TRY.md docs/DEVELOPMENT.md docs/DOMAIN_MODEL.md docs/AI_PROXY_PILOT_2026-12-06.md docs/SPEC.md docs/ARCHITECTURE.md docs/README.md
```

Expected: **無匹配**（對外檔若需連到已搬內容，應使用 `docs/internal/...` 或 `./internal/...`）。

根 README 現況只連 `docs/TRY.md`、`docs/DEVELOPMENT.md`、`docs/AI_PROXY_PILOT_2026-12-06.md`、`docs/README.md`——**不必**為 DOC-3 重寫文案；僅在發現舊路徑時修正。

- [ ] **Step 5: Commit**

```bash
git add README.md docs/SPEC.md docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/TRY.md docs/DEVELOPMENT.md docs/AI_PROXY_PILOT_2026-12-06.md
git commit -m "$(cat <<'EOF'
docs: retarget live links to docs/internal paths

EOF
)"
```

（若某檔無變更，略過該路徑即可。）

---

### Task 5: 修正 `docs/internal/` 內相對連結與 evidence 路徑

**Files:**
- Modify: `docs/internal/IMPLEMENTATION_PLAN.md`
- Modify: `docs/internal/EVALUATION.md`
- Modify: `docs/internal/QUESTION_PLANNER.md`
- Modify: `docs/internal/PRODUCT_SCENARIOS.md`
- Modify: `docs/internal/PILOT_CASES.md`
- Modify: `docs/internal/ROADMAP.md`
- Modify: `docs/internal/evidence/ai-proxy-pilot-2026-12-06/README.md`
- Modify if needed: `docs/internal/DESIGN_DECISIONS.md`

**Interfaces:**
- Consumes: Task 1 目錄深度（多一層 `internal/`）
- Produces: internal ↔ internal 同層連結正確；internal → 對外契約用 `../`

- [ ] **Step 1: 指回對外契約檔（多一層 `../`）**

在 `docs/internal/*.md` 中，將指向仍留在 `docs/` 的檔案由 `./X.md` 改為 `../X.md`：

| 目標 | 舊（在 internal 內失效） | 新 |
|---|---|---|
| SPEC | `./SPEC.md` | `../SPEC.md` |
| ARCHITECTURE | `./ARCHITECTURE.md` | `../ARCHITECTURE.md` |
| DOMAIN_MODEL | `./DOMAIN_MODEL.md` | `../DOMAIN_MODEL.md` |

已知至少出現在：

- `IMPLEMENTATION_PLAN.md` Authority
- `EVALUATION.md` Authority
- `QUESTION_PLANNER.md` Dependencies
- `PRODUCT_SCENARIOS.md` Authority
- `ROADMAP.md` Authority

同目錄互指（如 `./PILOT_CASES.md`、`./EVALUATION.md`、`./ROADMAP.md`）**維持 `./`**，勿改成 `../`。

- [ ] **Step 2: 修正 evidence README 深度與 cd 路徑**

檔案：`docs/internal/evidence/ai-proxy-pilot-2026-12-06/README.md`

1. 將指向試驗紀錄的連結由：

```markdown
[試驗紀錄](../../AI_PROXY_PILOT_2026-12-06.md)
```

改為：

```markdown
[試驗紀錄](../../../AI_PROXY_PILOT_2026-12-06.md)
```

2. 將指令區塊中的：

```sh
cd docs/evidence/ai-proxy-pilot-2026-12-06
```

改為：

```sh
cd docs/internal/evidence/ai-proxy-pilot-2026-12-06
```

- [ ] **Step 3: 抽樣驗證相對路徑可解析**

```bash
python3 - <<'PY'
from pathlib import Path
import re
root = Path('.')
files = [
    Path('docs/README.md'),
    Path('docs/SPEC.md'),
    Path('docs/ARCHITECTURE.md'),
    Path('docs/AI_PROXY_PILOT_2026-12-06.md'),
    Path('docs/internal/README.md'),
    Path('docs/internal/IMPLEMENTATION_PLAN.md'),
    Path('docs/internal/EVALUATION.md'),
    Path('docs/internal/QUESTION_PLANNER.md'),
    Path('docs/internal/PRODUCT_SCENARIOS.md'),
    Path('docs/internal/PILOT_CASES.md'),
    Path('docs/internal/ROADMAP.md'),
    Path('docs/internal/evidence/ai-proxy-pilot-2026-12-06/README.md'),
]
pat = re.compile(r'\]\(([^)#]+)(?:#[^)]*)?\)')
missing = []
for f in files:
    text = f.read_text(encoding='utf-8')
    for m in pat.finditer(text):
        target = m.group(1)
        if target.startswith(('http://', 'https://', 'mailto:')):
            continue
        if target.startswith('#'):
            continue
        p = (f.parent / target).resolve()
        if not p.exists():
            missing.append(f'{f}: {target} -> {p}')
if missing:
    print('MISSING:')
    print('\n'.join(missing))
    raise SystemExit(1)
print('OK: sampled markdown links resolve')
PY
```

Expected: `OK: sampled markdown links resolve`

- [ ] **Step 4: Commit**

```bash
git add docs/internal/
git commit -m "$(cat <<'EOF'
docs: fix relative links inside docs/internal

EOF
)"
```

---

### Task 6: 驗證清單（design §5／§7）+ 回歸測試

**Files:**
- 無新增實作檔；僅驗證與必要的最小修補（若驗證失敗，只修連結／文案，不擴 scope）

**Interfaces:**
- Consumes: Task 1–5 成果
- Produces: design §7 checklist 全綠的證據

- [ ] **Step 1: DOC-6／DOC-7 結構檢查**

```bash
test -f docs/internal/README.md
test -f docs/internal/provenance.md
test -f docs/internal/DESIGN_DECISIONS.md
test -f docs/internal/IMPLEMENTATION_PLAN.md
test -f docs/internal/ROADMAP.md
test -f docs/internal/EVALUATION.md
test -f docs/internal/QUESTION_PLANNER.md
test -f docs/internal/PRODUCT_SCENARIOS.md
test -f docs/internal/PILOT_CASES.md
test -d docs/internal/evidence
test -f docs/README.md
test -f docs/TRY.md
test -f docs/SPEC.md
# 舊位置應不存在
test ! -e docs/DESIGN_DECISIONS.md
test ! -e docs/evidence
```

Expected: 全部 exit 0。

- [ ] **Step 2: 對外無重建免責**

```bash
rg -n "原始位元組|could not be retrieved|byte-preserving|Source and revision" \
  README.md docs/README.md docs/TRY.md docs/DEVELOPMENT.md docs/SPEC.md \
  docs/ARCHITECTURE.md docs/DOMAIN_MODEL.md docs/AI_PROXY_PILOT_2026-12-06.md
```

Expected: 無匹配。`docs/internal/provenance.md` **應**仍含該說明（不在此指令範圍）。

- [ ] **Step 3: 確認未越界（DOC-3／DOC-8／規格大刪）**

```bash
# 根 README 不應因本批被大幅改寫；僅允許連結路徑微調
git log --oneline origin/main..HEAD
# SPEC／ARCHITECTURE 應只有連結路徑變更，不應砍正文大段
git diff origin/main --stat -- docs/SPEC.md docs/ARCHITECTURE.md README.md
```

Expected: SPEC／ARCHITECTURE diff 以連結路徑為主；無大段刪除正文。

- [ ] **Step 4: unittest 回歸**

```bash
uv run python -m unittest discover -s tests
```

Expected: 全綠（文件-only，行為不變）。

- [ ] **Step 5: 可選——標記 design §7 checklist（不強制改 design 檔）**

人工對照：

- [x] 目標檔已 `git mv` 至 `docs/internal/`
- [x] `docs/internal/README.md`、`provenance.md` 存在
- [x] 對外 `docs/README.md` 已重寫且無重建說明
- [x] 根 README 與對外活文件連結已更新
- [x] 驗證 §5 通過
- [x] 未做 DOC-3／DOC-8／規格大刪減

- [ ] **Step 6: Commit（僅當本 task 產生修補時）**

若 Step 1–4 發現問題並修了檔案：

```bash
git add -A
git commit -m "$(cat <<'EOF'
docs: finish DOC-6/DOC-7 slim-down verification fixes

EOF
)"
```

若無需修補，**不要**空 commit。

---

## Self-review (plan author)

1. **Spec coverage:** §3.2 搬遷→Task 1；§3.3 新建→Task 2；§4.1 DOC-7 README→Task 3；§4.2–4.3 活連結→Task 4–5；§4.4 superpowers 不強制→未建 task；§5／§7→Task 6。刻意不做項列於 Global Constraints。
2. **Placeholder scan:** 無 TBD／TODO；連結表與檔案內容皆給出完整草稿。
3. **Consistency:** 路徑一律 `docs/internal/...`；對外相對連結 `./internal/...`；internal 指回 `../...`。

## Execution handoff

Plan complete and saved to `docs/superpowers/plans/2026-12-10-docs-slim-down.md`. Two execution options:

**1. Subagent-Driven (recommended)** — 每個 task 派一個新 subagent，task 間審查，迭代快  
**2. Inline Execution** — 本 session 用 executing-plans 依序執行，含檢查點  

Which approach?
