# AI-Guided Requirement Discovery & Negotiation Platform

**Design package v1.1.0 · 2026-12-03 · Decision-guided discovery revision**

需求不是使用者提供給系統的一個既定輸入，而是使用者與 AI 共同探索後形成的結果。

目前 repo 已有單機瀏覽器 pilot，以及可用 Docker Compose 啟動的登入平台。
平台以 PostgreSQL 保存工作區、專案、探索場次和 RD 交接，並已實作
Enterprise Wiki、Project Wiki 與 Session Wiki。瀏覽器探索預設採 B，可設定使用 B+R。
M0 的代理評估用於工程迭代。正式 M2 配對評估、真人 RD 校準與真人 pilot 待完成。
試用方式見 [TRY.md](./TRY.md)，部署見 [DEVELOPMENT.md](./DEVELOPMENT.md)，正式里程碑見 [實作計畫](./IMPLEMENTATION_PLAN.md)。

## Reading order

| Document | Version | Responsibility |
|---|---|---|
| [SPEC.md](./SPEC.md) | 0.4.3 | Product vision, scope, hypotheses and phase gates |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 0.4.3 | Execution, ownership and failure boundaries |
| [DOMAIN_MODEL.md](./DOMAIN_MODEL.md) | 0.2.3 | Semantic items, typed operations, evidence and invariants |
| [QUESTION_PLANNER.md](./QUESTION_PLANNER.md) | 0.2.3 | Decision-guided actions, convergence Reviewer, optional filters |
| [EVALUATION.md](./EVALUATION.md) | 0.2.3 | Experiments, metrics and decisions |
| [ROADMAP.md](./ROADMAP.md) | 0.1.2 | Original phase gates and proposed product scope |
| [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) | 1.1.0 | M0–M2 tasks and optional M3 |
| [DESIGN_DECISIONS.md](./DESIGN_DECISIONS.md) | 1.1.0 | Decision index, tradeoffs and unresolved choices |
| [PRODUCT_SCENARIOS.md](./PRODUCT_SCENARIOS.md) | 1.1.0 | Synthetic end-to-end examples; not evaluation fixtures |

## Release delta (v1.1.0)

- Reframe discovery as simulating the discussion process of experienced RD: help users form/reaffirm decisions with their own rationale; not fill a requirements form.
- B+R is product prototype: independent Discovery Reviewer judges value of another user-actionable discussion, then Question Planner responds. Normal completion requires latest convergence recommendation plus user confirmation. No fixed session length, no long-running graph, pause/export always allowed.
- A and B retained, B+R added separately; C/D optional, old semantic Reviewer renamed Turn Critic. Product benefit unproven; no new enterprise dependencies.
- Add early real-user pilot and independent RD next-action assessment; retain residual count primary and monitor decision ownership, action utility and stopping quality.
- The persistent RD handoff pilot establishes workspace, project and session ownership. The current platform includes workspace rules in Enterprise Wiki, project rules in Project Wiki and session evidence in Session Wiki.

## Source and revision note

Four files (SPEC, ROADMAP, README, PRODUCT_SCENARIOS) were edited from accessible v1.0.0 original bytes. Six files (ARCHITECTURE, DOMAIN_MODEL, QUESTION_PLANNER, EVALUATION, IMPLEMENTATION_PLAN, DESIGN_DECISIONS) were reconstructed as revised specifications using the accessible v1.0.0 text because original archive/raw Project bytes could not be retrieved. The six are not byte-preserving diffs; retain v1.0.0 for comparison of fine-grained legacy details. No original files or external repository overwritten. Version changes, B+R name, initial three-call path, four-attempt cap and 3–5 user pilot are proposed planning choices, not measured results.
