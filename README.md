# SpecDialectic

**AI-guided requirements discovery and engineering handoff.**

[English](#english) · [繁體中文](#zh-hant)

[![CI](https://github.com/arthur422tp/SpecDialectic/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/arthur422tp/SpecDialectic/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

<a id="english"></a>

## What is SpecDialectic?

SpecDialectic is an open-source, self-hosted research prototype that helps requesters and engineers turn ambiguous ideas into actionable software requirements.

Requirements often begin as a proposed solution rather than a well-understood problem. Ordinary chat can help explore ideas, and project management tools can track agreed requirements, but the transition between the two still depends on people asking the right questions.

SpecDialectic explores that transition: an AI assistant asks consequential questions, maintains a structured draft alongside the conversation, and helps the requester distinguish **what has been decided, what remains open, and who should investigate it**. The requester can then hand a specific revision to an engineer for review.

### See it in action

Suppose a requester says, “I want an alert when a stock reaches a target price.”

Instead of immediately generating a specification, SpecDialectic helps clarify the first release: Which market? Which notification channel? Should another crossing trigger a new alert? The requester might choose Taiwan stocks, iPhone notifications, and one alert per target price. Market-data latency and licensing remain questions for engineering to investigate.

![Discovery conversation with a live structured requirement draft](docs/images/discovery.png)

The requester can export the draft as Markdown or, in the team platform, submit a revision for engineering review. Engineers can record technical constraints and propose a next step; the requester can accept or return their reply.

![Engineering review of a submitted requirement revision](docs/images/rd-handoff.png)

*Screenshots show the actual interface with demonstration conversations. The current browser UI is in Traditional Chinese.*

### Key features

- **Conversational discovery:** Clarify goals, constraints, scope, and unresolved questions without forcing users through a fixed questionnaire.
- **Evidence-linked requirement state:** Track human decisions, AI proposals, verification status, decision reasons, and evidence separately.
- **Optional independent review:** Check whether another useful question remains, surface blockers, and recommend confirmation when appropriate.
- **Human-in-the-loop handoff:** Keep submitted revisions separate from evolving drafts, with engineering feedback and requester disposition.
- **Project knowledge:** The team platform supports scoped Session, Project, and Enterprise Wikis, with Open Knowledge Format (OKF) exports.
- **Self-hosted, configurable models:** Use a compatible Chat Completions endpoint; run a local browser pilot, CLI, or persistent team platform.

## Quick start

Clone the repository:

```bash
git clone https://github.com/arthur422tp/SpecDialectic.git
cd SpecDialectic
```

Choose one of the following. The single-machine pilot and CLI do not require a database or an `.env` file.

**Local browser** — Python 3.11+ and [uv](https://docs.astral.sh/uv/):

```bash
uv run --locked python -m discovery.web
```

**Docker browser** — Docker with Compose:

```bash
docker compose -f compose.pilot.yaml up --build
```

For either browser option, open **http://127.0.0.1:8765**.

**Interactive CLI** — Python 3.11+ and uv:

```bash
uv run --locked specdialectic
```

At the first interaction, provide a full Chat Completions URL supporting JSON mode, a model name, and an API key if required. Endpoints must use HTTPS when a key is supplied. The browser pilot asks for model settings again after a restart.

Choose **Quick discovery** (default) or **Independent review** when starting a conversation.

For accounts, workspaces, persistent PostgreSQL storage, shared Wikis, and engineering handoff, use the [team platform setup](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose). See [Try it locally](docs/TRY.md) for additional configuration and usage notes.

## How it works

SpecDialectic uses LangGraph to orchestrate model calls, while the application owns requirement validation, committed state, and human confirmation. The model proposes changes; it does not directly authorize them.

The independent-review strategy follows this simplified flow:

```mermaid
flowchart TD
    U[Requester message] --> C[Load state and optional knowledge]
    C --> E[Extract typed patch]
    E --> V[Validate and preview]
    V --> R[Independent discovery reviewer]
    R -->|Continue| P[Plan next question or reply]
    R -->|Converged| S[Summarize and recommend confirmation]
    R -->|Blocked or inconclusive| F[Explain blockers or safe fallback]
    P --> K[Commit turn]
    S --> K
    F --> K
    K --> O[Updated draft and reply]
    O --> H[Human confirmation when recommended]
```

Three strategies support both practical use and controlled comparisons:

| Strategy | Design |
| --- | --- |
| A — Strong chat | Conversational baseline without structured requirement state |
| B — Structured discovery | Typed patch, deterministic validation, and direct response in one ordinary model call |
| B+R — Independent review | Extraction, review of the validated preview, and question planning; normally three model calls, with bounded attempts |

Engineering details include typed domain patches, evidence validation, session-level concurrency controls, checkpointing and interrupt/resume, and SSE streaming. PostgreSQL is the authoritative business store in the team platform; graph checkpoints hold execution state. The UI renders committed changes rather than treating model-generated text as proof of a successful update.

**Stack:** Python · LangGraph · Pydantic · FastAPI · PostgreSQL · JavaScript · Docker · uv

## Research and project status

The central research question is whether structured discovery and independent review improve requirement clarification and engineering handoff compared with a strong conversational baseline, without excessive cost, user burden, or premature convergence.

The current public pilot uses two scenarios with AI-simulated requesters and independent AI review. All three strategies produced the same overall engineering actionability distribution. B and B+R each received fewer follow-up questions than A, but B+R used more model calls than B. This small study does **not** establish superiority over ordinary chat.

The next planned validation includes frozen paired comparisons, human requester sessions, and independent engineering review. Feature expansion is currently constrained pending that evidence.

SpecDialectic is a working research prototype, not a production-certified requirements management system.

- [Pilot report and limitations](docs/AI_PROXY_PILOT_2026-12-06.md)
- [Evaluation protocol](docs/internal/EVALUATION.md)
- [M2 validation plan](docs/internal/M2_EVIDENCE_RUNBOOK.md)

## Documentation and development

| Document | Description |
| --- | --- |
| [Specification](docs/SPEC.md) | Problem definition, scope, and product hypotheses |
| [Architecture](docs/ARCHITECTURE.md) | Graph execution, state ownership, persistence, and failure handling |
| [Domain model](docs/DOMAIN_MODEL.md) | Typed requirements, evidence, revisions, and validation |
| [Executable invariants](docs/internal/INVARIANTS.md) | Properties checked by regression and property-based tests |
| [Development and deployment](docs/DEVELOPMENT.md) | Setup, tests, and team platform deployment |
| [Documentation index](docs/README.md) | Further design and research material |

Run local checks:

```bash
uv sync --locked --group dev
uv run --group dev ruff check src tests
uv run --locked python -m unittest discover -s tests -v
```

GitHub Actions also runs the test suite with PostgreSQL integration enabled. See the development guide for the database test setup.

Feedback, reproducible failure cases, and contributions are welcome through [GitHub Issues](https://github.com/arthur422tp/SpecDialectic/issues). Please use authorized, non-sensitive examples when sharing conversations or traces.

Released under the [MIT License](LICENSE).

---

<a id="zh-hant"></a>

## 繁體中文

**透過 AI 協助需求探索、決策形成與工程交接。**

SpecDialectic 是一個開源、可自行部署的 AI 需求探索研究原型，協助需求方與工程師將模糊的想法逐步轉化為可採取行動的軟體需求。

需求方經常從想要的功能或解法開始描述，卻尚未釐清真正的目標、範圍與限制。一般聊天工具適合發想，專案管理工具適合追蹤已形成的需求，但兩者之間的探索過程仍仰賴參與者提出適當的問題。

SpecDialectic 嘗試補足這段過程：AI 在對話中提出會影響決策的問題，同步維護結構化需求草稿，區分**已決定的事項、尚待釐清的問題，以及應由誰查證的限制**，最後由需求方將特定版本交給工程師審查。

### 使用情境

例如需求方提出「我想做一個股票到價提醒」。系統協助釐清第一版的市場範圍、通知方式及重複提醒規則。需求方可能決定只支援自選台股、iPhone 推播、每個設定價只提醒一次；行情延遲與授權則留給工程端查證。

[查看實際介面與交接範例](#see-it-in-action)。

### 主要功能

- **對話式需求探索：** 釐清目標、範圍、限制與未決問題，不要求使用者填寫固定格式的表單。
- **具證據的需求狀態：** 分別追蹤人類決策、AI 提案、驗證狀態、決策理由與對話依據。
- **獨立審查：** 選擇性檢查仍有沒有值得追問的問題，揭露阻礙，並在適當時機建議確認草稿。
- **人工確認與工程交接：** 將送審版本與持續更新的草稿分離，保留 RD 回覆及需求方的處置結果。
- **專案知識庫：** 多人平台支援 Session、Project 與 Enterprise Wiki，並提供 OKF 匯出。
- **自行部署與模型配置：** 支援相容的 Chat Completions 端點，可使用本機瀏覽器、CLI 或持久化多人平台。

### 快速開始

```bash
git clone https://github.com/arthur422tp/SpecDialectic.git
cd SpecDialectic
```

下列三種方式擇一，均不必預先建立 `.env` 或資料庫。

| 方式 | 指令 |
| --- | --- |
| 本機瀏覽器（Python 3.11+、uv） | `uv run --locked python -m discovery.web` |
| Docker 瀏覽器（Docker Compose） | `docker compose -f compose.pilot.yaml up --build` |
| 終端機（Python 3.11+、uv） | `uv run --locked specdialectic` |

瀏覽器版開啟 **http://127.0.0.1:8765**。第一次開始對話時，填入支援 JSON 模式的 Chat Completions 完整網址、模型名稱，以及選填的 API 金鑰。提供金鑰時須使用 HTTPS 端點。

開啟新對話時可以選擇預設的「快速探索」或「獨立審查」。單機瀏覽器版重啟後需重新設定模型。需要多人帳號、工作區、PostgreSQL 持久化與 RD 交接時，請參閱[多人平台部署](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose)及[試用說明](docs/TRY.md)。

### 技術架構

系統透過 LangGraph 管理 Agent 執行流程；LLM 提出具型別的需求變更，由應用程式執行驗證、提交狀態及人工確認。

| 策略 | 設計 |
| --- | --- |
| A | 一般對話，作為實驗對照組 |
| B | 結構化需求探索，包含 Patch 產生與確定性驗證 |
| B+R | 加入獨立需求審查與後續問題規劃 |

多人平台以 PostgreSQL 作為業務狀態的權威來源，LangGraph Checkpoint 則負責執行狀態。系統亦實作 Interrupt/Resume、SSE Streaming、具證據的狀態驗證、並行控制及 Property-based Testing。

[查看架構流程圖](#how-it-works) · [架構文件](docs/ARCHITECTURE.md) · [Domain Model](docs/DOMAIN_MODEL.md)

### 研究與目前進度

本專案的核心研究問題是：**結構化需求探索與獨立審查，能否在可接受的成本與使用者負擔下，比一般 LLM 對話更有效地促進需求釐清與工程交接？**

目前公開 Pilot 僅有兩個案例，由 AI 模擬需求方並由另一個 AI 進行獨立審查。三組策略的整體工程可行動性評級相同；B 與 B+R 的額外追問較少，但 B+R 使用更多模型呼叫。現有證據不足以證明優於一般對話。

下一階段將進行正式配對評估、真人需求方試用及獨立 RD 評估。在取得相關證據前，暫不擴大產品功能。現階段為可運行的研究原型，尚非經正式生產環境驗證的需求管理系統。

[試驗報告](docs/AI_PROXY_PILOT_2026-12-06.md) · [評估方法](docs/internal/EVALUATION.md) · [開發與部署](docs/DEVELOPMENT.md) · [完整文件索引](docs/README.md)

歡迎透過 [GitHub Issues](https://github.com/arthur422tp/SpecDialectic/issues) 提供試用回饋、可重現案例與開發建議。分享對話與 Trace 時請使用已獲授權且不含敏感資訊的案例。

本專案採用 [MIT License](LICENSE)。
