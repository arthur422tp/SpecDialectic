# AI-Guided Requirement Discovery & Negotiation Platform

**Design package:** v1.1.0 · **Last updated:** 2026-12-11 · Decision-guided discovery revision

需求不是使用者提供給系統的一個既定輸入，而是使用者與 AI 共同探索後形成的結果。

目前 repo 已有單機瀏覽器 pilot，以及可用 Docker Compose 啟動的登入平台。
平台以 PostgreSQL 保存工作區、專案、探索場次和 RD 交接，並已實作
Enterprise Wiki、Project Wiki 與 Session Wiki。瀏覽器探索預設採 B，可設定使用 B+R。
M0 的代理評估用於工程迭代。正式 M2 配對評估、真人 RD 校準與真人 pilot 待完成。
試用方式見 [TRY.md](./TRY.md)，部署見 [DEVELOPMENT.md](./DEVELOPMENT.md)。

## Reading order

| Document | Document version | Responsibility |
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
