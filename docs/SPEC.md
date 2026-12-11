# AI-Guided Requirement Discovery & Negotiation Platform

- **Document version:** 0.4.3
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `active-contract` — experiment-first specification
- **Project type:** Side project（是否開源尚未決定）
- **Last updated:** 2026-12-11
- **Current implementation scope:** P0a only
- **Previous version:** SPEC v0.4.2

> 需求不是使用者提供給系統的一個既定輸入，而是使用者與 AI 共同探索後形成的結果。

## 0. Implementation scope and document authority

本文件定義產品願景、階段邊界、產品假設及驗收方向。**目前只授權實作 P0a；P0b、P0c、P1、P2 是後續候選階段，不是當前 backlog。** 每一階段須依前一階段的證據另行決定是否啟動。

| Status | Meaning |
|---|---|
| `accepted` | 已採納的產品原則或當前階段必須滿足的要求 |
| `experimental` | 待比較的設計；不預設有效，不得成為其他功能的必要依賴 |
| `deferred` | 保留的後續設計，當前不得實作 |
| `rejected` | 不採用的做法 |

本版為階段範圍的權威來源。Companion documents 為 ARCHITECTURE v0.4.3、DOMAIN_MODEL v0.2.3、QUESTION_PLANNER v0.2.3、EVALUATION v0.2.3、ROADMAP v0.1.2，並附 IMPLEMENTATION_PLAN 與 DESIGN_DECISIONS v1.1.0。P0b 以後的延後設計集中在 ROADMAP；本版是修訂後的規劃基線，而非實驗已通過或開發已完成。本文不定義完整 API、資料庫 schema 或 Graph node contracts。

## 1. Product overview

### 1.1 Problem

軟體需求提出者（PM / User）與實作者（RD）經常存在資訊、認知與技術知識落差。使用者可能尚未理解自己的需求、直接提出解法而未說明動機、忽略資料及技術限制，或在溝通中改變範圍卻未察覺。工程人員因而反覆追問、重新評估或重工。過往決策及領域知識也難以累積。

一般聊天可以協助 brainstorming，既有專案管理工具可以管理已形成的需求。本產品欲驗證兩者之間的缺口：模擬資深 RD 如何在模糊構想中找出值得討論的問題、比較方案與取捨、協助使用者形成或重新確認自己的選擇，並讓 RD 理解接下來要做什麼。結構化狀態是支援此過程的工具，而不是產品價值本身。

### 1.2 Product vision

| Capability | Value |
|---|---|
| Decision-guided Requirement Discovery | 幫助需求方釐清問題、探索選項、形成或重新確認偏好及理由 |
| Discovery Reviewer | 評估是否仍有可執行且具決策價值的討論行動；建議收斂、繼續或暫停，不批准需求 |
| Structured Requirement State | 保存重要資訊、證據、矛盾、未決問題及意圖演化 |
| Requirement Negotiation | 讓 PM 與 RD 基於相同的正式版本討論及確認限制 |
| Project Knowledge | 從經確認的需求、技術事實與決策累積同一專案可長期重用的知識；不預設跨專案共享 |

最終定位是 Jira、Linear、Notion、Spec-Driven Development 工具及 Coding Agent 的上游需求探索與協商層，不取代專案管理工具。

### 1.3 Non-goals

不做 Sprint Planning、工時追蹤、人力配置、績效考核、逐句審查人類對話、AI 自動批准需求、自動開發完整系統或企業級治理平台。P0a 也不以正式的多使用者產品、漂亮 UI 或完整流程管理為目標。

## 2. Product principles (`accepted`)

- **AI as a thinking partner:** 允許回答、比較、反例、摘要、探索與停止，而非每輪都要求回答問題或確認欄位。
- **Problem before solution:** 優先理解問題與目標；結論可以是不開發新系統或不使用 AI。
- **Dynamic discovery:** 根據當前需求與使用者知識調整討論，不強制填完固定問卷。
- **Human ownership:** AI 可提議，不得將假設當成事實、建議當成決策或代替人做正式批准。
- **Intent preservation:** 保存原始動機與合理演化，允許使用者改變主意；區分新偏好與錯誤覆寫。
- **Evidence and accountability:** 資訊來源、事實驗證與需求採納是不同概念；證據引用不等於驗證完成。
- **Proportional clarification:** 問題的價值取決於它能否改善後續決策，而非能否填滿欄位。
- **Adaptive convergence:** 正常完成前由獨立 Discovery Reviewer 審查下一步價值，再由使用者確認；沒有固定對話輪數。暫停與草稿匯出永遠允許，不能冒充收斂。
- **Decision ownership:** 改變與堅持原選擇都可能是好結果；保存有來源的理由，不以改變次數獎勵 AI 說服。
- **Readiness over completeness:** 可供 RD 評估與可開始開發是兩個不同的門檻；具體 workflow 延至 P0c。
- **Experiment before platform:** 未被證明有價值的元件，不得因架構完整性而變成強制依賴。

## 3. Hypotheses and evidence

| ID | Hypothesis | Status |
|---|---|---|
| H1 | 相較同等能力的普通 LLM 對話，結構化需求狀態與動態討論策略能減少重要且原可由 PM 釐清的剩餘問題 | experimental / primary |
| H2 | 上述改善不以更多無效追問、捏造資訊、意圖流失、範圍縮減或過高成本為代價 | experimental / guardrail |
| H3 | 問題歷史與明確篩選規則比單靠 LLM 自由選題更有效 | experimental |
| H4 | Turn Critic 的語意審查及有界修正帶來足以抵銷延遲與成本的增益 | experimental |
| H5 | 版本化 PM↔RD 協商與雙 Gate 減少實際溝通及重工成本 | experimental / P0c |
| H6 | 同一專案累積的具來源及適用性的知識能減少重複釐清及不一致決策，改善探索和技術評估 | experimental / P1 |
| H7 | 引導能促進使用者自主、可解釋的需求形成／重新確認，且 RD 能指出可行動的下一步 | experimental / product validity |
| H8 | 獨立 Discovery Reviewer 比直接選題更能選擇高價值行動、避免過早停止或無效追問，且額外成本可接受 | experimental / B vs B+R |

H1–H4、H7、H8 為 P0a 研究範圍；H5、H6 不屬於初期實驗的成功條件。元件正確執行不等於假設成立。若 baseline 打平或更好，必須據實報告；不得直接用新增 Agent 補救。

## 4. Roles and target workflow

| Role | Responsibility |
|---|---|
| PM / User | 提出問題，形成及修正偏好，確認其意圖與正式交付內容 |
| RD | 評估實作限制、資料與可行性，提出並驗證正式追問，確認開發就緒 |
| AI | 協助探索、提議狀態修改、指出缺漏或矛盾、整理文件、評估探索收斂及提供可選單輪語意審查 |

P0a 僅需要 PM 對話角色，以及在系統外閱讀實驗文件的評審；不實作 RD 帳號或 RD Workspace。

目標產品的工作流：初始構想 → AI Discovery → 結構化草稿與 Markdown → PM 確認及送審 → RD 技術評估 → 正式追問及修訂 → 開發就緒確認 → 經授權的專案知識累積。**P0a 結束於可匯出的探索草稿，並不正式送審或宣稱開發就緒。**

## 5. Delivery stages

| Stage | Purpose | Scope status |
|---|---|---|
| P0a — Research Prototype | 驗證 Discovery 是否比強 baseline 更有效 | current |
| P0b — Interactive Discovery | 擴大真人互動驗證、狀態可見性與編輯體驗 | deferred |
| P0c — Negotiation MVP | 驗證版本化交接及跨角色協商 | deferred |
| P1 — Project-scoped Knowledge-grounded Collaboration | RD AI 與專案知識循環 | deferred |
| P2 — Advanced Research / Integrations | 學習式策略、進階檢索及外部工具整合 | deferred |

### 5.1 P0a — Research Prototype

最小交付物：單一 PM 多輪對話、結構化需求狀態、Typed Patch、問題歷史、Discovery Reviewer 與 Question Planner、收斂確認、Markdown 匯出、可重播的實驗 runner 與 metrics，及早期真人需求方 pilot。CLI 用於工程重播，真人 pilot 使用最小 B+R 網頁，可對話、查看草稿、暫停／繼續、確認與匯出。

單一 LangGraph Discovery workflow；B 保留原有單次 proposal baseline；B+R 將需求萃取、確定性驗證、收斂審查及討論規劃分開。每輪保存合法修改並結束 invocation；整個 session 可跨任意輪迭代，正常完成需 Reviewer 建議收斂及使用者確認。工程與評估 runner 可使用 in-memory repository，並將實驗紀錄寫入本地檔案。下一個有登入的持久化 RD 交接試驗採 PostgreSQL 與 Docker Compose，驗收範圍見 [IMPLEMENTATION_PLAN.md §6](./internal/IMPLEMENTATION_PLAN.md#6-next-milestone-persistent-rd-handoff-pilot)。

Discovery Reviewer 為 B+R 產品原型的必要節點；B 保留為不含此節點的對照。另一個 Turn Critic 預設 OFF，SHADOW／ACTIVE 為可選 M3。Ranking formula 不列入必做項目。先完成 A/B，接著完成 B+R 與同一 pilot 對照（見 §8）；C 只有在 B trace 出現目標錯誤時才實作，D 須有 SHADOW 證據。

正式雙 Gate、Accepted Baseline、完整 RD 協商工作區、正式追問、context epoch、digest、持久化 checkpointer、Wiki 與企業整合仍由 ROADMAP 保留。收集交接證據的工程試驗依實作計畫 §6 驗收，P0a 研究驗收依 §10。

### 5.2 P0b and later (`deferred`)

P0b、P0c、P1、P2 的範圍與設計見 [ROADMAP.md](./internal/ROADMAP.md)。各階段依 §10.2 的證據另行決定是否啟動。

## 6. Functional requirements

FR 編號沿用 v0.3.0，以便後續同步；階段與內容以本版為準。P0b 以後的 FR 內容移至 ROADMAP，此處只留編號與指引，編號不重用。

### FR-001 — Conversational exploration [P0a / accepted]

從自然語言構想開始，多輪探索問題、動機、目標、使用情境、範圍、功能、限制、資料、驗收與替代方案。維度是提示而非表單。使用者可要求解釋、摘要、改變話題或停止；系統不強迫每輪提問。

### FR-002 — Structured state and typed patches [P0a / accepted]

需求項目具有穩定 ID、語意類別、內容、來源與證據引用、可理解的採納／不確定性標記，以及必要的外部驗證責任。原始對話保留獨立紀錄。最小 schema 必須區分使用者陳述、AI 推論、外部事實是否待驗證及人類是否採納方案；不要求完整多軸狀態機、歷史 ItemRevision 表或關係圖。

LLM 只提出受限的增量操作（如新增、修訂、否決）；Repository 狀態僅由驗證後的程式碼修改。操作逐一驗證：無效操作丟棄並記錄原因，不連帶丟棄其他獨立的合法操作。空 Patch 合法；無新資訊的摘要或措辭變動不應推進草稿 revision。採納／否決及人類驗證報告的改變須引用較新的人類訊息或明確人工修正；有效承諾與驗證須綁定目前命題，保守失效依 DOMAIN_MODEL §4.3.1；修正萃取錯誤的內容可引用本 session 任何相關人類訊息，標記為修正並量測，不要求使用者重述已說過的話。不能靠引用 ID 本身證明語意成立。已知矛盾需揭露，不得默默覆寫。

優先提供可能相關的既有項目給模型，減少重複新增；確定性檢查可攔截明確重複 ID／內容，近義重複仍須量測，不宣稱已完全解決。Schema 與測試在實作中演化，詳細欄位由 DOMAIN_MODEL 定義。

### FR-003 — Dynamic discussion planning [P0a / accepted + experimental]

候選討論行動包含提問、回答、比較、摘要、揭露衝突、延後及停止。每輪最多一個主要問題，但可不問；這是所有組（含 A baseline）共用的產品原則，不是 B 的機制。先實作直接選題（B）；只有 B 的 trace 顯示篩選所針對的錯誤確實發生時，才比較篩選策略（C）。

篩選規則優先處理已回答、已詢問且未有新理由重問、責任不符、前置問題未解決及使用者要求延後等情況；是否超出已排除的範圍屬語意判斷，交由 prompt 與評估處理。以穩定 target ID、明確 owner、已記錄的依賴與歷史狀態進行確定性檢查；語意重複、關聯性與前提真實性可能仍需模型判斷，不得稱為完全確定性。允許有新證據或前提變動的合理重問。固定加權排序、Information Gain 或 learned policy 延後。

### FR-004 — Checklist and readiness [P0b/P0c / deferred]

P0a 只提供可檢查的狀態輸出及匯出中的未知事項，不實作正式 Checklist 或 Gate engine。後續設計見 ROADMAP §1.2。

### FR-005 — Markdown export [P0a / accepted]

從當前狀態匯出 Markdown，保存問題、目標、適用範圍與排除項、需求、限制、資料與驗收、已採納決策、假設、待決事項、驗證責任及必要來源。資訊不足時明示未知，不填造缺失欄位。優先使用 deterministic template；若使用 LLM 整理，仍須忠實於來源。輸出包含草稿 revision，但只是探索結果，不是正式提交版本。

主要指標由 judge 直接對各組可見 transcript 判定（見 §8.2），原生匯出只作次要比較，因此 B/C/D 不會單靠模板獲得主要指標優勢。

### FR-006 / FR-007 — Handoff and RD review [P0c, P1 / deferred]

見 ROADMAP §2.2。P0a 不實作。

### FR-008 — Revisions [P0a minimal; P0c formal / accepted + deferred]

P0a 以 draft revision 表示需求內容的業務版本：實質變更才推進，空操作／摘要不變更；turn ID 只作 trace 識別。正式版本化（submitted version、Review revision、確認失效）見 ROADMAP §2.2。

### FR-009 — Decisions and provenance [P0a basic; P1 full / accepted + deferred]

P0a 保存原始訊息與項目證據引用，以及明確採納／否決的來源。正式決策紀錄與完整 Ledger 見 ROADMAP §2.2、§3.1。不得因 Ledger 延後而捏造來源或刪除必要證據。

### FR-010 – FR-013 — Knowledge, formal clarification and accepted baseline [P0c, P1 / deferred]

見 ROADMAP §2.2、§3.1。P0a 無 Wiki 依賴，也不實作正式追問狀態機。

### FR-014 — Turn Critic (formerly Semantic Reviewer) [P0a experimental; P0b conditional]

Reviewer 僅審查 AI 候選修改及討論計畫的語意品質：意圖偏移、無證據假設、矛盾、重要遺漏及問題價值。Schema、ID、權限與合法操作由程式驗證。Reviewer 不審查人類每句話、不具有批准權。

| Mode | Behavior |
|---|---|
| OFF | 預設，不呼叫 Reviewer |
| SHADOW | 在已記錄的候選與對話上離線審查，不改變原結果 |
| ACTIVE | 在實驗分支內回饋指定操作或計畫，允許最多一次修正；修正後重新驗證及必要審查 |

ACTIVE 的候選與審查結果須對應同一不可變候選／執行識別；候選變更後舊審查不可沿用。單次同步執行不使用 digest 或 canonical serialization。若 Reviewer 指出只有部分操作存在語意問題（結構無效操作的逐一丟棄屬 FR-002 的基本驗證），移除被拒絕及依賴它的操作、重新驗證剩餘集合及回覆；只有獨立且通過所需審查的操作可保存。若無法安全分離、審查未完成或超出預算，保留原狀態及原始對話，提出必要釐清。Partial Patch 不得繞過驗證或讓正式承諾成立。

OFF / SHADOW 不跳過任何 deterministic validation。先量測 SHADOW 的真問題比例與漏判，再決定 ACTIVE 的必要性；不預設 Turn Critic 能提高品質。

### FR-015 — Discovery convergence review [P0a / accepted product behavior; experimental effectiveness]

Discovery Reviewer 讀取本輪驗證後的候選狀態、原始對話與實際問題歷史，獨立評估是否仍存在使用者能參與、可能改變決策或有用下一步的討論行動。允許解釋、比較、揭露矛盾與確認，不只提問。判定 CONTINUE、CONVERGED 或 BLOCKED；失敗為 INCONCLUSIVE。Question Planner 根據 findings 決定回覆。不得以欄位齊全、問題數或 checklist 百分比判定收斂；不得把外部技術未知強迫交給 PM。正常完成需 CONVERGED 與使用者明確確認同一已提交探索結果。使用者可拒絕收斂、繼續探索、停止、暫停或匯出未完成草稿；外部阻塞、模型失敗與實驗預算停止不等於審查通過。已知外部未知可在不影響有用交接時保留於收斂摘要，含 owner 與下一步。任何新需求輸入後須重新審查；AI 收斂不等於正式 Handoff Gate、Development Gate 或可行性批准。

### FR-016 — Decision evolution and ownership [P0a / accepted]

保留初始動機、現行選擇、候選／否決方案及人類實際提供的選擇理由；無理由時標未知，不強制補寫。用原始訊息、穩定 ID、patch/trace 保存變更脈絡，不建立完整 Decision Ledger。鼓勵比較而非誘導，允許不採納 AI 建議。評估以使用者理解、採納證據及 RD 下一步為準，不以選擇改變數量為目標。

## 7. Target dual-gate contract (moved)

雙 Gate 的產品語意與權責表移至 [ROADMAP.md](./internal/ROADMAP.md) §2.3，仍是產品層的唯一定義。本節保留編號，以免其他文件的章節引用失效。

## 8. Evaluation strategy

### 8.1 Experiment order and arms

| Arm | Structured state | Discovery Reviewer | Explicit filtering / Turn Critic |
|---|---|---|---|
| A — Strong Chat Baseline | No | No separate call | No |
| B — Stateful Discovery | Yes | No separate call | No |
| B+R — Decision-guided Discovery (product prototype) | Yes | Yes | No |
| C — Constrained Discovery | Yes | No separate call | Filtering; optional |
| D — Reviewed Discovery | Yes | No separate call | Filtering + Turn Critic; optional |

A/B 保留以隔離 stateful package；B vs B+R 比較獨立收斂審查、分離規劃及其額外 compute 的組合增益；A vs B+R 檢查產品原型整體價值。C/D 為既有可選分支，不是 B+R 的前置依賴。所有組共用強 discovery 原則、至多一個主要問題、同等可見互動機會與停止權；A/B 也應依下一步價值自然收斂，不刻意弱化。實驗可見 turn cap 僅為量測邊界，不是產品完成條件。只在開發集決定主要 held-out 比較，記錄計算量差異並另做資源匹配分析。

先做授權真實補問抽樣（粗略機會估計）、A/A 雜訊、8–12 個配對案例 A/B 與 B+R；可分批先 A/B 再 B+R，但同一凍結 protocol。P0a 同時做 3–5 名真人需求方探索性 pilot（非 powered sample），不教 prompt、不提示缺欄，帶真實授權需求使用 B+R 測試網頁。C/D 與 A+N ablation 依 EVALUATION 啟動；不得因增加 reviewer 就宣稱有效。

### 8.2 Data and judging

混合自建情境（控制失敗模式）、公開 GitHub feature requests（外部真實案例）、經授權的真實專案補問紀錄（僅作開發集）及 P0a 真人探索性 pilot（P0b 再擴大）。Pilot 須刻意包含結構化狀態理應有幫助的情境（長對話、中途改變心意或前後矛盾、一次提供大量資訊）；只在短對話中比較時，強模型從 transcript 就能追蹤全部資訊，平手也說明不了設計好壞。GitHub issue 的提出者常本身就是工程師，與 PM↔RD 落差不同，需列為效度限制。真實 issue 只提供初始內容與當時可得資訊；後續回答作為模擬者的分階段資訊，區分預先存在事實與討論後新偏好。Maintainer 問題是參考而非唯一正解。排除無法重建脈絡或含敏感資訊的案例；保存來源、選取準則及開發／保留集切分。可能的模型既有資料污染應在結果中揭露。

以同模型、同初始輸入、同等可見互動機會（相同回覆上限與每輪提問原則）與共通實驗停止邊界進行配對。模擬者不得得知組別；可行時使用不同模型家族，並記錄模擬偏誤。主要指標由 judge 直接對各組匿名化的可見 transcript 判定，並標出每個 target 在哪一則訊息被解決，因此可另得「第 k 次回覆後的剩餘數」曲線，並區分停止及 carried-forward；此曲線為最終持續解決的回溯指標。各組 transcript 另經相同、凍結且不接收組別標記的程序產生共同文件，供人類 RD 閱讀及次要評估；不得補入對話外事實。保留原生文件作次要比較，記錄統一格式造成的資訊遺失與可能的盲評洩漏。

開發期以 LLM judge 協助標註，抽取少量人工案例檢查一致性、偏差與 rubric；judge 與受測模型盡量分離，隨機匿名呈現。正式 held-out 評估需要獨立人工 RD 覆核，不能以 LLM judge 自評替代。Pilot 後凍結主要受測組、模型設定、實務改善門檻、評分 rubric 及保留集；不得以正式結果反選最佳組別。

### 8.3 Metrics

主要指標：RD 仍需提出的、會實質影響需求範圍或實作方式、且原本可由 PM 探索階段釐清的不同問題數。已揭露但本可釐清的 pending 仍計入；合理留待 RD 或外部擁有者確認的事項另行報告。不得靠省略原始需求、縮小範圍或虛構解答降低分數。

令 N 為配對情境數，q(i,g) 為情境 i、組別 g 的主要問題數。報告組平均 Q(g) = sum_i q(i,g) / N、配對差 q(i,A) − q(i,g)、分布與不確定性；Q(A) > 0 時才報相對改善率。失敗及未完成不得從分母靜默排除，依預先凍結的 rubric 報告並做敏感度分析。

| Secondary / guardrail | Definition direction |
|---|---|
| Intent preservation / scope changes | 原始目標及合理演化是否保留，是否無據增減範圍 |
| Unsupported assumptions | 缺少支持卻被呈現為事實、承諾的陳述 |
| Duplicate item rate | 重複語意項目數 / 全部有效項目數；依固定標註準則 |
| Repeated / irrelevant questions | 無正當理由的重問與無關提問 |
| Total clarification cost | 可見輪次、使用者時間／負擔、後續補問成本（P0a 為估計，P0b/c 實測） |
| Reliability / completion | 狀態錯誤、失敗及未完成案例；操作驗證丟棄率（依原因）與內容修正頻率 |
| Latency / token cost | 每輪與每情境的呼叫數、token、耗時與分位數 |
| Turn Critic quality | 實際問題命中、誤擋、漏判、修正後品質與額外成本 |
| Decision evolution / ownership | 形成、修改、縮小、拒絕或重新確認選擇的對話證據與自主性；不獎勵變更次數 |
| Discussion action utility / stopping | 可能及實際決策價值、過早收斂、無收益追問、合理轉介 |
| User understanding / RD actionability | 真人需求方自行說明原本目標、現行選擇及理由；盲評 RD 說明下一步、未知及責任 |

Duplicate item rate 只適用於有結構化項目的組別；分母為零時標記 N/A。主指標保留 residual count，但不能單獨建立資深 RD 模擬價值；H7 的真人雙向理解與可行動性是必要的產品驗證證據，非模型 PASS 可替代。不可推論已證明 PM↔RD 流程或 Wiki 的價值。

## 9. Non-functional requirements

| ID | P0a requirement |
|---|---|
| NFR-001 Traceability | 保留原始對話、證據引用、狀態變更、實驗設定與輸出 |
| NFR-002 Reliability | 無效操作不破壞有效狀態，也不連帶丟棄其他獨立的合法操作；P0a 單程序依序執行，不需 turn 重放冪等或過期候選檢查（見 ROADMAP §1.5） |
| NFR-003 Extensibility | 僅保留能獨立測試或比較的最小邊界，不提前抽象未實作功能 |
| NFR-004 Transparency | 明示假設、AI 推論、使用者決策與未驗證事實 |
| NFR-005 Usability | 自然討論，不強制逐項確認；有明確延遲預算 |
| NFR-006 Privacy | 僅使用授權或可公開案例；不傳送未獲授權的企業資料或秘密 |
| NFR-007 Observability | 記錄每輪 latency、calls、tokens、錯誤、重試及 patch / planning 結果；避免不必要敏感 trace |

### 9.1 Provisional latency budgets (`experimental`)

| Metric | Initial target |
|---|---:|
| A/B/C ordinary turn LLM calls | 1–2 |
| B+R ordinary turn LLM calls | 3 (extract, review, plan/reply); ≤4 total attempts |
| B+R complete-turn P95 | ≤20 s (provisional) |
| ACTIVE turn LLM calls | ≤4 total, including any repair/re-review |
| Time to first meaningful user-visible text | ≤3 s, if streaming supported |
| Ordinary complete-turn P95 | ≤10 s |
| ACTIVE complete-turn P95 | ≤20 s |

這些是待實測的目標而非承諾。以固定模型與環境記錄端到端時間（含驗證、必要保存、排隊與重試）；小樣本 P95 僅作描述。若無法同時達成，優先減少呼叫、調整輸出長度或停用可選 Turn Critic；若 B+R 無法滿足成本，記錄限制並重新比較，不靜默跳過 Reviewer 卻標記通過。若後續採平行回覆及狀態萃取，回覆須明示 provisional，不可先宣稱已保存、使用尚未生效的狀態做正式承諾，或讓下一輪讀取未完成的修改。P0a 不必建置背景 queue。

## 10. Acceptance and phase decisions

### 10.1 P0a functional acceptance

| Test | Expected behavior |
|---|---|
| 模糊初始需求與偏好未形成 | 能探索或比較，不擅自確認 |
| 使用者陳述未驗證外部事實 | 標記待驗證，保存來源，不當成事實 |
| 多輪新增／修訂／否決 | 保留穩定 ID、歷史訊息與有效狀態 |
| 修正較早漏萃取的內容 | 可引用既有訊息修正並標記，不要求使用者重述 |
| 摘要或無新資訊改寫 | 無不必要的狀態修改及 revision 增量 |
| 無效 ID／操作 | 只丟棄該操作並記錄原因；不破壞狀態，不連帶丟棄其他獨立操作 |
| 重複項目或合理重問 | 可觀察並測量重複；篩選組避免已知無效提問，允許有理由重問 |
| 使用者缺乏回答權責 | 可延後或指派驗證角色，不捏造解答 |
| 停止或匯出 | Markdown 忠於目前狀態、明示未決資訊；未收斂不冒充完成 |
| B+R 收斂 | 高價值行動存在則繼續；無適當行動才建議收斂；使用者明確確認；新輸入使舊 verdict 不可確認 |
| B+R 外部阻塞／失敗 | 暫停或草稿匯出，不逼問或虛構；不標記 CONVERGED |
| 真人 pilot | 取得需求方原始目標、現行選擇及理由的自主敘述，與 RD 下一步盲評；記錄不足及負面案例 |
| Reviewer OFF / SHADOW | 不改變原本的同步決策；仍執行必要驗證 |
| ACTIVE 修正或部分保存（僅實驗分支） | 不沿用過期審查；獨立有效操作可保留；預算耗盡安全回覆 |
| 實驗重播 | 可辨識案例、組別、模型與設定，追溯對話和主要指標 |
| 無 RD Workspace、Wiki、checkpoint | P0a 所有必要功能可執行 |

### 10.2 Decision to advance

P0a 的完成條件是交付可重播 A/B/B+R 原型、配對 pilot 及真人 pilot 報告，而不是所有實驗假設都成立。P0b 的啟動條件是：經事前定義的 pilot 判讀，至少有值得追蹤的品質改善訊號、真人雙向理解／可行動性證據支持產品價值、無明顯 guardrail 惡化，且成本具可行性；若訊號不足，先修正、追加小型確認實驗或停止，不自動進入下一階段。

在 pilot 正式執行前記錄判讀方式，包括 A/A 雜訊下的門檻，以及主要指標打平、但原生匯出可信度明顯較佳時屬 GO 或 ITERATE（見 EVALUATION §10.1）；實務改善門檻及正式比較樣本量仍需依 pilot 校準並於 held-out 評估前凍結。P0b 須擴大真人互動與保留集評估，確認可用性及有意義的改善，才決定是否投入 P0c。P0c 需以真實或可代表實際協商的 PM/RD 情境驗證 H5，再決定 P1；P1 各元件仍須分別驗證 H6 等假設。

若 baseline 更有效、成本過高或不能保留意圖，接受負面結果。新增複雜架構不是成功條件。

若探索品質打平但原生匯出可信度改善，依 EVALUATION §10.1 判為 ITERATE；可提出獨立 artifact-centric 研究，重新預註冊效用與門檻，而非自動授權 P0b/P0c。H1、H5、H6 是不同產品假設；替代驗證路徑須另行明確批准。

## 11. Implementation roadmap

| Milestone | Scope | Evidence / exit |
|---|---|---|
| M0 | 固定 pilot 目標、案例選取與 baseline prompt；抽樣分類真實補問；建立基本 trace / judge（含 target 解決位置）；A/A 雜訊估計 | 可重播 A 組；H1 既有補問機會估計與 A/A 雜訊；記錄判讀準則 |
| M1 | 最小 State、Typed Patch、直接選題、B+R 收斂拓樸與 Question Planner、CLI、Markdown | 通過核心不變式與收斂路由測試；完成 B / B+R |
| M2 | A/B/B+R 配對 pilot 與 3–5 名真人 pilot；檢查決策形成、自主性、遺漏、重複、意圖與成本 | 有配對結果、真人雙向理解／可行動性及錯誤分析；決定是否測更多元件 |
| M3 (optional experiment) | 先在 B trace 標註 C 所針對的錯誤率，確實發生才實作 C 篩選；Turn Critic SHADOW；有充分理由才實作 D ACTIVE | C 的目標錯誤機會比例、個別增益及額外成本報告 |
| M4+ (deferred) | P0b / P0c / P1，見 ROADMAP §5 | 依 §10.2 逐階段決定 |

Python、Pydantic、LangGraph 為 P0a 技術，CLI 與本地 traces 支援工程重播。持久化 RD 交接試驗已選 PostgreSQL 與 Docker Compose。React、FastAPI、Langfuse 仍為後續候選。每個探索 session 應有自己的可迭代 OKF 知識庫，作為後續討論的記憶與原始證據的索引。Session、Project 與工作區共用 Wiki 的適用範圍見 [ROADMAP.md §3.1](./internal/ROADMAP.md#31-scope-and-requirements-from-spec-54-fr-010--fr-011)。

## 12. Research directions and open decisions

研究方向：尚未形成的意圖表示、Sequential Decision / Question Planning、語意去重與狀態演化、Adaptive Stopping、跨角色語意對齊及專案知識演化。需求可能在討論中形成，而非預先存在的固定 ground truth，因此不直接把問題規劃等同於 Information Gain Maximization。學習式策略與額外模型訓練不在 P0a。

待決：pilot 案例來源與判讀準則、實際 item schema 與重複標註、模型／prompt 設定、Reviewer rubric、正式效果門檻及樣本量、後續 Gate 具體適用性與角色可見性、產品名稱及是否開源。不得將待決項目轉為默認實作義務。

## 13. Companion documents and next synchronization

| Document | Single responsibility |
|---|---|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | P0a 執行拓樸 |
| [DOMAIN_MODEL.md](./DOMAIN_MODEL.md) | 最小 schema、不變式、合法 patch |
| [QUESTION_PLANNER.md](./internal/QUESTION_PLANNER.md) | 討論策略、歷史、篩選與可比較實驗 |
| [EVALUATION.md](./internal/EVALUATION.md) | 資料集、組別、rubric、metrics 與凍結協議 |
| [IMPLEMENTATION_PLAN.md](./internal/IMPLEMENTATION_PLAN.md) | 當前 milestone、可執行任務及階段切換條件 |
| [DESIGN_DECISIONS.md](./internal/DESIGN_DECISIONS.md) | accepted / experimental / deferred / rejected 決策及理由 |
| [ROADMAP.md](./internal/ROADMAP.md) | P0b 以後的延後設計：範圍、雙 Gate、目標拓樸、領域概念、研究方向（不是 backlog） |

IMPLEMENTATION_PLAN 與 DESIGN_DECISIONS 已納入本次規劃基線。另附非驗收規格的 [PRODUCT_SCENARIOS.md](./internal/PRODUCT_SCENARIOS.md) 供情境檢查。各概念只有一個權威定義，其他文件採連結引用。舊版設計保留歷史脈絡；不因本次延後就視為永久否決。

## 14. Revision history

- **0.4.3 (2026-12-03):** 重新聚焦 decision-guided discovery；新增獨立收斂審查、B+R、正常完成與暫停區分、真人 pilot 與雙向理解／可行動性驗證。保留 A/B 及原有 C/D 作獨立對照。
- **0.4.2 (2026-12-03):** 第一版設計基線：P1 改為 Project-scoped Wiki；同步 companion、實作計畫與決策紀錄；保留實驗先行與替代研究須重新批准。
- **0.4.1 (2026-12-03):** 審閱修訂。「每輪一個主要問題」改為所有組共用的核心指令；Patch 逐操作驗證、LLM 回覆不宣稱保存狀態；修正萃取錯誤不再要求更新的人類訊息；P0a 移除 turn 重放冪等與過期候選檢查；評估加入真實補問抽樣（H1 上限）、A/A 雜訊、judge 直接讀 transcript 並標出 target 解決位置、狀態壓力情境、C 的實作前提；P0b 以後的設計移至 ROADMAP；修正跨文件版本與舊組別命名。
- **0.4.0:** Experiment-first。P0 拆為 P0a/P0b/P0c；先比較強 baseline 與最小 Discovery，縮減 domain、checkpointer、digest、排序及 Reviewer 的強制實作。引入延遲預算、外部案例、共同文件生成與低成本評審校準；保留雙 Gate、跨角色協商及 Wiki 的目標設計。
- **0.3.0:** Semantic Requirement Items、Planner、可配置 Reviewer/Revision、context epoch、雙 Gate 原子確認與同版本 answer-only resume。
- **0.2.0:** PM Discovery + 人工 RD review、雙 Gate、正式追問、版本隔離與 Accepted Baseline；Wiki 延後。
- **0.1.0:** 初版願景、角色、探索、協作、Checklist、Markdown 與 Wiki。

**The system should help people discover what they actually need before asking others to build it.**
