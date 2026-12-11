# AI-Guided Requirement Discovery & Negotiation Platform — Roadmap

- **Document version:** 0.1.2
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `deferred` — not a backlog
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) v0.4.3 定義階段範圍與啟動條件（§10.2）；本文件保存 P0b 以後的設計內容

> 這裡保存 P0b 以後的目標設計，讓現行文件只描述 P0a。內容不構成實作義務；每個階段依前一階段的證據另行決定是否啟動，啟動時再把相關段落搬回對應的現行文件並重新審視。

## 0. Purpose and layout

P0a 的真人探索性 pilot、質性收斂 Reviewer 與使用者確認已移入現行 SPEC；本文件中的 P0b 真人測試指擴大驗證與互動介面，不再是首次真人接觸。收斂建議不是本文件的兩道正式 Gate。

v0.4.0 時，延後設計分散在 SPEC、ARCHITECTURE、DOMAIN_MODEL、QUESTION_PLANNER、EVALUATION 各自的 deferred 段落，現行文件需要反覆標註「不得提前實作」。集中到這裡後，現行文件只描述要做的東西，實作者（包括 coding agent）可將 ROADMAP 作為獨立背景，而不把延後設計當成當前任務。雙 Gate 表（§2.3）仍是產品層對雙 Gate 語意的唯一定義。

各段標明原本所在的文件與章節；初版由原文件搬移；本版另補 Project Wiki 邊界、版本語意及候選研究路徑。

| Stage | Purpose | Sections |
|---|---|---|
| P0b — Interactive Discovery | 驗證真實使用者的 brainstorming、狀態可見性與編輯體驗 | §1 |
| P0c — Negotiation MVP | 驗證版本化交接及跨角色協商 | §2 |
| P1 — Project-scoped Knowledge-grounded Collaboration | RD AI 與專案知識循環 | §3 |
| P2 — Advanced Research / Integrations | 學習式策略、進階檢索及外部工具整合 | §4 |

## 1. P0b — Interactive Discovery

### 1.1 Scope (from SPEC §5.2)

PM 三欄介面：左側需求與對話、中央 brainstorming 與 Markdown、右側可編輯的需求狀態／Checklist。右側需區分已記錄、已採納、待驗證及衝突，顯示變更來源；不要求逐項確認。

加入必要的持久化、修正／撤銷、重啟恢復、真實使用者測試。是否將 Reviewer 放入互動主路徑由 H4 與延遲實測決定，不因進入 P0b 而自動啟用。

### 1.2 Checklist and readiness (from SPEC FR-004)

P0b Checklist 為業務狀態投影，而非模型自評；「已確認」必須有適用的人類確認紀錄，不能把整份草稿確認視為外部事實驗證。確認失效時顯示具體差異與重新確認入口，不以百分比宣稱 ready。P0c 雙 Gate 語意見 §2.3。

### 1.3 Architecture (from ARCHITECTURE §8.1)

將同一 Discovery Engine 接到 PM Workspace。左側 session/navigation、中央自然對話及草稿、右側可見且可編輯的狀態與 Checklist。使用者修正或撤銷經明確 application command 與同一 domain validation，避免以 LLM 直接覆寫。Checklist 是 committed state / confirmation 的 projection，不是模型評分。

持久化交接試驗已選 PostgreSQL，與應用程式及 migrations 由 Docker Compose 啟動。P0b 可沿用該儲存基礎。引入 Postgres checkpointer 做執行狀態恢復。第 3 階段落地 turn-local lookup／confirm interrupt；第 4 階段於本批以 FastAPI 換 HTTP server，並以 SSE 串流 progress／token（權威 UI 僅 `done` view）。Reviewer 預設是否啟用取決於 H4 與實測 latency。

### 1.4 Domain concepts (from DOMAIN_MODEL §7)

從同一語意資料延伸人工修正、撤銷、重啟恢復、可見 Checklist。Checklist 是 committed state 及適用確認紀錄的投影，不是額外權威資料；「已記錄」不等於「已確認」。項目人類採納、外部事實驗證及正式草稿確認仍分離。若將來新增確認操作，UI 必須展示具體差異與確認失效原因，不能以整份草稿確認將未驗證外部事實變成已驗證。

### 1.5 Mechanisms deliberately omitted from P0a (removed in the v0.4.1 review)

P0a 是單程序、依序處理的 runner，同一 session 不會有並行 turn，回覆在程序內直接返回。以下機制因此自現行文件移除；P0b 起若出現並行 turn、網路交付或重啟恢復的需求，再依實際情況加入：

- **Turn 重放冪等：** 已 commit 但 client 未收到回覆時，以原 turn ID 取回原 outcome，不重做 LLM 或 Patch；同 turn ID 搭配不同輸入時拒絕；區分同 ID retry 與使用者以新 turn ID 再次提交相同文字。
- **Expected revision 檢查：** commit 時比對 base revision，拒絕過期候選。
- **交付狀態：** QuestionEvent 的 `delivery: unknown | returned | failed`，以及 C 的 `previous_delivery_failed` 重問理由；`unknown` / `failed` 不視為確定已曝光。
- **持久化與重啟恢復：** 持久化交接試驗選用 PostgreSQL；引入 Postgres checkpointer 做執行恢復。第 3 階段落地 turn-local lookup／confirm interrupt；第 4 階段於本批以 FastAPI 換 HTTP server，並以 SSE 串流 progress／token（權威 UI 僅 `done` view）。

## 2. P0c — Negotiation MVP

### 2.1 Scope (from SPEC §5.3)

RD 人工 Workspace、版本化 Markdown、正式追問、雙 Gate、必要的角色授權及版本一致性。保留原設計的權責分離，不以完整 Jira-like workflow 為目標。最小協商閉環為 PM 確認 v1 → RD 退回／追問 → PM 回覆或修訂 → 必要時提交 v2 → RD 驗證 → 開發就緒。

### 2.2 Functional requirements (from SPEC §6)

**FR-006 — Handoff.** PM 明確確認當前內容後提交不可變快照。確認與提交須驗證當前 revision 及 Handoff Gate；過期預覽不得提交。P0a 不實作。

**FR-007 — RD review [P0c manual; P1 AI-assisted].** RD 對特定已提交版本進行評估、補問與可行性確認，不覆寫 PM 草稿。P1 AI 只提出技術推論及建議，不代替 RD 批准。

**FR-008 — Formal revisions.** P0c 加入不可變 submitted version、獨立 Review revision 與確認失效。執行框架 checkpoint 不作為業務版本；引入 Postgres checkpointer 做執行恢復。第 3 階段落地 turn-local lookup／confirm interrupt；第 4 階段於本批以 FastAPI 換 HTTP server，並以 SSE 串流 progress／token（權威 UI 僅 `done` view），且不引入 context epoch。

**FR-009 — Formal decisions.** P0c 記錄正式決策者、適用版本、理由及時間；P1 再考慮完整 Ledger。

**FR-012 / FR-013 — Formal clarification and accepted baseline.** 探索性問題不同於 RD 正式追問。PM 回覆不等於結案；RD 驗證後才可結案。未結案追問跨版本保留，只有補證據且未改需求時允許在同一版本繼續評估。開發就緒只適用於最新有效版本，必要證據失效時撤銷就緒、保留歷史 Baseline。P0a 不實作上述狀態機。

### 2.3 Dual-gate contract (from SPEC §7)

兩道門檻的語意為已採納產品原則；具體規則為後續待驗證的最小 policy。本表是產品層的權威定義，其他文件應連結而非複製。

| Check | Handoff: 可供 RD 評估 | Development: 可開始開發 |
|---|---|---|
| Problem / objective | 至少具可理解的問題與目標 | 仍有效且已確認 |
| User / scope | 具初步情境、邊界與已知排除項 | 確認可實作範圍 |
| Data / access | 未知可以保留，揭露且有負責角色 | 當前範圍必要資料與權限已驗證 |
| Feasibility | 可以交由 RD 評估 | RD 已確認適用的技術限制與可行性 |
| Acceptance | 有初步預期成果 | 有可驗證的適用驗收條件 |
| Open issues | 無阻礙有意義技術評估的未決問題 | 無阻塞開發的未結案問題；非阻塞者經 RD 知悉 |
| Authority | PM 確認當前草稿並主動提交 | RD 確認最新已提交版本與有效證據 |

例如資料查詢系統的目的與範圍已明確，但正式資料權限未知，可以送審；若開發依賴正式資料，權限未驗證便不能開工。若明確重新界定為合成資料原型，則依該範圍另行判定，不以縮小範圍假裝原需求已完成。

P0c 優先使用少量明確的 deterministic checks，不預建通用 rule engine。正式狀態只由具權責的人類操作與後端驗證更新。

### 2.4 Architecture (from ARCHITECTURE §8.2)

保留版本化交接，但此階段前不實作。PM Discovery Graph 與 RD 人工工作區透過共享業務記錄協作，不在圖內等待 RD 回覆。

```mermaid
flowchart LR
    PM[PM Discovery Workspace] <--> DG[Discovery Graph]
    DG <--> R[(Domain Repository)]
    PM --> CMD[Explicit application commands]
    RD[RD Manual Review Workspace] --> CMD
    CMD <--> R
    R --> V[Version-bound handoff and review]
    V --> RD
    V --> PM
```

雙 Gate 產品語意與正式交接約束見 §2.2–§2.3；此處不複製狀態機。保留 submitted version 不可變、Review 綁定版本、PM 回覆與 RD 結案分離、必要時重送與 readiness revocation。正式批准由具權責的人類命令執行，Graph 不具批准權。優先小量明確檢查，不預建通用 rule engine。是否需要 context epoch 或其他 concurrency fence，屆時由跨角色併發風險決定。

### 2.5 Domain concepts (from DOMAIN_MODEL §7)

保留 §2.3 的雙 Gate 及 §2.2 的正式交接語意。預期概念包含不可變 `RequirementVersion`、revision-bound `DraftConfirmation`、version-bound `Review`、`ClarificationRequest` 與回答／結案歷史、`AcceptedBaseline`。PM 回覆與 RD 驗證結案須分離；新版本不接受舊 Review 的批准；必要證據失效可撤銷當前就緒但保留歷史。僅補證據且內容未變時可依 §2.2（FR-012/013）恢復同版本評估。是否引入 context epoch、細粒度依賴失效、正式 item confirmation 或通用 policy engine，由當時真實的併發與權責需求決定。不在 P0a 建立上述 class、table、command 或 lifecycle。

**版本語意待定（P0c design checkpoint）：** 尚未提交的 PM draft 修改不應自動修改或撤銷既有 submitted-version Review。新提交版本不得沿用舊批准。目前 §2.2–2.3 要求最新有效版本開發就緒；未來須明確決定新提交尚未通過時，既有 accepted baseline 是否仍授權原範圍開發。建議區分 latest submitted version、active accepted baseline 與 next draft，並由具權責者明確替換或撤銷 baseline；此為待確認候選，不在本版改寫 Gate 權威規則。

### 2.6 Evaluation (from EVALUATION §10.3)

P0c: compare existing PM↔RD workflow to versioned negotiation using representative tasks, measure total PM/RD effort, avoidable clarification cycles, erroneous readiness and rework. Test dual gates separately from elicitation.

## 3. P1 — Project-scoped Knowledge-grounded Collaboration

### 3.1 Scope and requirements (from SPEC §5.4, FR-010 / FR-011)

P1：獨立 RD Technical Review Graph、每個 Project 各自的 LLM Wiki、具來源及適用性的唯讀知識檢索、經人工批准的 Wiki 更新、完整 Decision Ledger。Project Wiki 是專案長期語意記憶；PM/RD 在同一 project 授權範圍內共用，不預設跨專案存取。目標 Wiki 採 Markdown，OKF-compatible 為候選，檢索實作依實驗決定。

**FR-010 / FR-011 — Project Wiki and knowledge integration.** 按需讀取當前 Project 的領域知識、資料定義、API 規格、技術限制及歷史決策；保留 provenance 與適用性。與當前需求衝突時揭露，不自動採用。知識抽取與 Create / Update / Link 須獨立批准，普通聊天不直接寫入 Wiki。P0a 無 Wiki 依賴，也不要求 no-op provider。

#### Project knowledge boundary (accepted target design; implementation deferred)

| Record | Authority / purpose |
|---|---|
| Conversation / Project Records | 原始討論、證據與事件；不是 Wiki 摘要的替代品 |
| Requirement State / Version | 當前需求及不可變正式版本 |
| Decision Ledger | 具脈絡的決策、替代方案、理由與版本 |
| Project Wiki | 同一專案可重用的業務概念、資料與 API 規格、技術限制、工作流程及經確認的經驗 |

每個 Project 擁有獨立 Wiki namespace 與授權邊界；同一 Project 可包含多個需求探索 session 及版本。檢索必須由可信的 project context 限定範圍，不能由 LLM 自行指定其他專案；PM/RD 依各自授權讀取。Wiki 中的知識不能自動升級為當前需求的事實或決策。Wiki entry 應保留來源、適用範圍、擁有者與驗證／更新資訊；可選 Markdown index 與 progressive disclosure，不預先決定儲存或檢索引擎。

知識循環：需求探索／RD 評估 → 具證據的 KnowledgeProposal → 有權責人類核准 → Create/Update/Link Project Wiki → 下一輪同專案探索或評估按需讀取。否決或未批准提案不得作為已確認知識；衝突、過期或適用性不明時揭露並請適當角色驗證。決策紀錄留在 Ledger，不把所有專案事件複製進 Wiki。

例：RD 確認某 KPI API 每五分鐘更新，經核准納入該 Project Wiki；數月後 PM 提出秒級通知，Discovery Graph 可引用此限制並詢問時效取捨，而非重新請 RD 發現同一事實。

#### Wiki 的適用範圍與推出順序

| 範圍 | 歸屬與內容 | 排程 |
| --- | --- | --- |
| Session LLM Wiki | 每個探索 session 各有一份 OKF 知識庫，隨多輪探索、需求改版和 RD 回覆累積。保留決策、理由、待驗證事項及原始證據引用，依 session 權限讀取。 | 已有持久化日誌與輪內檢索。每個有變更的台北日曆日匯出一份 OKF 文件。 |
| Project LLM Wiki | 同一 Project 內跨 session 可重用的資料定義、規格、已驗證限制與決策。 | 保留 P1 目標，依專案重用情境啟動。 |
| Global LLM Wiki（工作區共用） | 某家公司或合作團隊的規定、開發習慣與審查準則。以工作區為授權邊界，條目須有擁有者、適用範圍及人工批准。 | 在 Project 知識循環驗證後評估，未排期。 |

平台以 workspace → project → discovery session 作為資料與權限歸屬。首批
PostgreSQL migration 保存帳號、成員、版本化交接，以及瘦化的
`discovery_sessions.state`（不含 `snapshot.messages`）；已提交的對話列存於
append-only 的 `discovery_messages`，載入時 hydrate 進既有
`Snapshot.messages`。平台的 Session Wiki
從草稿與 RD 回覆產生；Project 與工作區共用規則由各自有權限的人發布。三種
範圍均提供 OKF v0.3 匯出。完整知識提案、來源關聯管理、審核與進階檢索
依後續知識情境擴充。
Session 摘要是衍生資料，原始對話與送審快照仍是證據。跨範圍提升須經有權
人員批准並驗證適用性。工作區共用 Wiki 的可見性由工作區授權決定。

### 3.2 Architecture (from ARCHITECTURE §8.3)

```mermaid
flowchart LR
    PM[PM Workspace] <--> DG[Requirement Discovery Graph]
    RD[RD Workspace] <--> TG[Technical Review Graph]
    DG <--> R[(Domain Repository)]
    TG <--> R
    DG --> K[Read-only knowledge retrieval]
    TG --> K
    W[(Project Wiki)] --> K
    R --> P[Knowledge update proposal]
    P --> H[Human approval]
    H --> W
```

保留原本的雙 Graph 設計：各自獨立編譯，每輪執行有界；PM 可編輯草稿，RD 只能針對指定 submitted version 討論與提出候選技術評估。RD review thread 綁定送審版本；新版本只帶入經授權且仍適用的上下文，不自動重播全部舊對話或沿用失效批准。

Wiki 檢索提供具來源和適用性的唯讀上下文。Session Wiki 可從已提交的
場次紀錄更新衍生條目；Project 與工作區共用 Wiki 的發布或跨範圍提升仍需
有權人員批准。OKF v0.3 是目前的內容與交換格式；關鍵字、階層式或其他檢索
策略依知識實驗結果選擇。

### 3.3 Domain concepts (from DOMAIN_MODEL §7)

保留 project-bound、具來源、適用性、授權與人工批准的 Decision Ledger / KnowledgeProposal；Project 及權限契約於 P0c/P1 實際啟動時定義。Wiki 內容不是當前需求的自動事實；不可直接覆寫已採納決策。詳細契約在 P1 啟動後設計。

### 3.4 Evaluation (from EVALUATION §10.3)

P1: evaluate successive tasks within the same project. Compare a project-Wiki arm against a strong baseline with equivalent accessible evidence and budget (e.g. source records available on demand); measure repeated clarification, inconsistent decisions, provenance, applicability/conflict handling and knowledge reuse. Hold source knowledge fixed for retrieval comparisons; evaluate accumulation/update and the RD agent separately. Test project isolation and stale/conflicting knowledge without cross-project leakage. These are research directions, not current runner requirements.

## 4. P2 and research directions

### 4.1 Scope (from SPEC §5.4)

P2：學習式 Question Planning、Adaptive Reviewer、Hybrid / Dense Retrieval、進階依賴失效與權限管理、Jira / Linear / GitHub / Coding Agent 整合等。皆不屬於目前需求。Global Wiki 與跨專案知識重用屬未排期 Future option（§3.1），不列 P1/P2 必要交付。

### 4.2 Question-planning research (from QUESTION_PLANNER §9)

#### 4.2.1 Heuristic ranking

舊版排序式保留為研究候選。令 $I(q)$、$A(q)$、$D(q)$、$C(q)$ 分別表示問題 $q$ 的影響、可回答性、前置解鎖價值及成本（ordinal model assessments），舊式為：

$$r(q)=2I(q)+2A(q)+D(q)-C(q).$$

當各項都由同一 LLM 評估，確定性計算不代表評分具客觀性，也無證據顯示此式優於模型直接排序。未來如有足夠 traces，可固定候選與 hard filters，比較原排序、heuristic ranking、學習式排序，控制模型與資源預算。P0a 不產生四個分數、不調權重、不建立 ranking service。

#### 4.2.2 Sequential decision formulation

令 $h_t$ 為第 $t$ 輪可觀察的對話歷史與目前需求狀態，$a_t$ 為討論行動，$o_{t+1}$ 為下一個使用者回覆，$T$ 為停止時間，$\pi(a_t\mid h_t)$ 為討論策略，$U(h_T)$ 為最終探索成果的效用，$c(h_t,a_t,o_{t+1})$ 為該輪溝通成本，$\lambda\ge 0$ 為成本權重。研究目標可抽象寫成：

$$
\max_{\pi}\;\mathbb E_{\pi}\left[U(h_T)-\lambda\sum_{t=0}^{T-1}c(h_t,a_t,o_{t+1})\right].
$$

實際期望還依賴未知的使用者回應與偏好演化機制；目前沒有已校準的 transition model、utility 或 reward。使用完整可觀察 history 是為避免假定現有 DraftSnapshot 已具 Markov sufficiency；若未來取得合理 latent state model，再研究 POMDP 等形式化。此式不是可直接執行的 optimizer，也不代表應採 RL。

對於已存在但未知的外部事實 $Z$，令 $O_q$ 為詢問 $q$ 可能得到的觀察，$H(Z\mid h_t)$ 為條件 entropy，資訊增益可表示為：

$$
\operatorname{IG}(q\mid h_t)=H(Z\mid h_t)-\mathbb E_{O_q\mid h_t}\big[H(Z\mid h_t,O_q)\big].
$$

這需要合理定義的未知變量與機率分布；目前沒有足以估計的資料，模型自評分數不是校準後的機率。使用者偏好也可能因比較、解釋及新資訊而形成或改變，不能假定有固定 ground truth 等待揭露。Information Gain 只適合某些資訊蒐集子問題，並不等同整體需求探索效用。未來研究需區分 factual elicitation 與 preference formation、控制認知負擔及人類自主性。

#### 4.2.3 Adaptive stopping and knowledge-aware planning

P0a 已採用獨立 Discovery Reviewer 的質性 adaptive stopping；此處延後的是數值化／學習式策略，不是收斂機制本身。未來可探索何時下一輪的預期效益低於成本、何時應轉介 RD，以及專案知識能否改善問題選擇。

令 $Q_t(a)$ 為在歷史 $h_t$ 下採取行動 $a$ 後、對後續決策與自主性帶來的期望淨價值（含時間與認知成本），$\epsilon$ 為最低值得繼續討論的效益。研究上可考察 $\max_{a\in\mathcal A_t} Q_t(a)>\epsilon$，其中 $\mathcal A_t$ 是可執行討論行動集合。此為單步近似，不等於全局 optimal stopping；可能有多步才解鎖的價值。沒有已校準 utility、回應分布或門檻，不在 P0a 做數值評分或 VOI optimizer。模型的質性 CONVERGED 只是可錯的估計，須由真人與盲評驗證。LLM Wiki、雙 Gate、跨角色協商仍依 SPEC 各自階段驗證；不因研究式存在而提前加入 retrieval、正式 Gate 或 RD Graph。

## 5. Deferred milestones (from SPEC §11)

| Milestone | Scope | Evidence / exit |
|---|---|---|
| M4 (deferred) | P0b PM UI、可編輯狀態、持久化、擴大真人測試 | 用戶體驗與 held-out 結果支持下一階段 |
| M5 (deferred) | P0c RD 人工協商、雙 Gate、版本化交接 | H5 證據、最小協商閉環與正確性測試 |
| M6 (deferred) | P1 RD AI 與知識循環 | 分別驗證元件貢獻 |

階段依 SPEC §10.2 啟動。探索品質、交接可信度、協商成本及知識重用是不同價值假設；若 P0a residual tie 但 export integrity 改善，僅可依 EVALUATION 的 ITERATE 路徑另行設計 artifact-centric validation，不能直接跳過 P0b 或自動開啟 P0c。

## 6. Revision history

- **0.1.2 (2026-12-03):** 區分 P0a 質性收斂與後續數值化 VOI/optimal stopping，真人 pilot 提前；Project Wiki 與雙 Gate 設計不變。
- **0.1.1 (2026-12-03):** 每個 Project 的獨立 Wiki、同專案知識循環、Global Wiki 延至未排期 Future；補版本語意待決與替代研究路徑。
- **0.1.0 (2026-12-03):** 自 SPEC v0.4.0 §5.2–5.4、FR-004/006/007/010–013、§7、§11 M4–M6，ARCHITECTURE v0.4.0 §8，DOMAIN_MODEL v0.2.0 §7，QUESTION_PLANNER v0.2.0 §9，EVALUATION v0.2.0 §10.3 搬移；新增 §1.5，記錄 v0.4.1 審閱自 P0a 移除的一致性機制。
