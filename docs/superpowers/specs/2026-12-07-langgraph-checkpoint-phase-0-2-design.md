# LangGraph 階段 0＋1＋2（含連線池／縮鎖）設計

- **日期：** 2026-12-07
- **來源：** 《SpecDialectic 架構審查與 LangGraph 改造計畫》§5、§6 第二批項 7／部分項 11
- **狀態：** 設計已核准，待實作計畫
- **前置：** Batch A（開源／安全 P0）可並行審核；本批不依賴 interrupt
- **後續：** 階段 3（interrupt）、階段 4（streaming／換 HTTP server）、messages 表拆分、文件瘦身

## 1. 目標與範圍

在**不引入 interrupt**的前提下，完成 LangGraph 改造階段 0、1、2，並落地審查所述的最小 DB-8（連線池＋縮短 `explore` 列鎖），為之後的 interrupt／重播打好基礎。

### 納入

| 階段 | 內容 |
|---|---|
| 0 | 文件改寫（允許 checkpointer；no long-running *run*）；`reset_turn`；路由改 truthiness；圖只 compile 一次；每請求依賴經 `configurable`／LangGraph 1.2 context |
| 1 | `ModelAttempt.id`；`model_attempts` 依 id 去重之自訂 reducer；`review_graph` subgraph＋wrapper；對外維持 `max_attempts=4` |
| 2 | `PostgresSaver`，`thread_id = session_id`；migrate 內 `setup()`；msgpack allowlist；checkpoint revision 落後於業務 DB 則丟棄重建；`delete_thread`／prune 路徑 |
| DB-8 最小 | psycopg 連線池；`explore` 不在 LLM／graph run 期間長持 `FOR UPDATE NOWAIT` |

### 刻意不做

- 階段 3：`interrupt`、移除手刻 `lookup_offer`／confirm 閘門
- 階段 4：streaming、更換 HTTP server
- DB-2／DB-3：messages 表拆分、完整 `state_version` 升級框架（本批僅用樂觀併發所需之版本比對）
- DOC-6／DOC-3：文件大瘦身、README 大改版

### 作法

採**單線前置再掛 saver**：實作順序嚴格 0 → 1 → 2（可同規格、分 commit），避免一次大改無法定位回歸。

## 2. 設計原則（審查 §5.2）

1. **一 turn 仍是一次 run；一 session 是一個 thread**（`thread_id = session_id`）。不把整個 session 變成長時間執行的單一 run。
2. **業務表仍是權威；checkpoint 只是執行狀態。** `discovery_sessions`／handoffs／wiki 維持 DD-003 精神。不用 checkpoint 取代 `state` jsonb。
3. **狀態分兩類：** turn-scoped（`error`、`review`、`preview`、`action`、`proposal` 等）每輪由 `reset_turn` 清空；session-scoped 只保留必要欄位。

## 3. 文件變更（階段 0 前置）

| 位置 | 變更 |
|---|---|
| `src/discovery/graph.py` docstring | 移除「without a checkpointer」；改為 per-turn run，可掛 checkpointer，業務表權威 |
| `docs/ARCHITECTURE.md` §2.1、§3A.2 | 「no long-running *run*」；允許執行用 checkpointer |
| `docs/ROADMAP.md` FR-008 等 | 階段 2 引入持久化 checkpoint；interrupt 仍標後續 |
| `docs/DESIGN_DECISIONS.md` | 更新 DD-003／DD-022 或新增 DD：checkpoint ≠ 業務權威；一 turn 一 run |
| `docs/DEVELOPMENT.md` | 連線池、checkpoint setup／prune、`thread_id`、與業務非原子之說明 |

不在本批刪除或重寫無關的內部研究編號文件（DOC-6 另案）。

## 4. 圖生命週期與依賴注入

- **Compile 一次：** 平台與 pilot web 在啟動（或首次需要時）建立並 compile 策略圖；`view`／`explore` **不得**每請求 `build_web_graph`＋compile。
- **每請求依賴：** `retrieve`（及任何每請求才有的 callable）經 LangGraph 1.2 的 `config["configurable"]` 或官方 context API 傳入（實作時以 1.2.x 文件為準）。禁止閉包捕捉每請求 `db`。
- **雙路徑：**
  - CLI／單元：`DiscoveryGraph` 可繼續 in-memory `sessions`。
  - 平台：業務 DB 載入 snapshot → `invoke`（帶 `thread_id`）→ 寫回業務 DB；checkpoint 並行由 saver 維護。

## 5. `reset_turn` 與路由

- 入口增加 `reset_turn`（置於載入 session 後、提案／extract 前）：將 turn-scoped key 重設為「空」（`None`／缺省），避免 checkpointer 殘留。
- `route_on_error`：由 `"error" in state` 改為 truthiness（例如 `bool(state.get("error"))`）。
- 無 checkpointer 時行為與現況等價；加 saver 後跨 turn 不得因上輪 `error` 誤進 `fallback`。

## 6. Reducer 與 `review_graph`（階段 1）

- `ModelAttempt` 新增穩定 `id`（建立時 `uuid4().hex`）。
- `model_attempts` 使用自訂 reducer：依 `id` 合併去重並保序；**禁止**父子圖對同一 key 裸用 `operator.add` 導致重複計數。
- 抽出 `review_graph` subgraph（review → 條件 repair → 供路由使用的 verdict／review 狀態）。
- 父圖以 **wrapper node** 呼叫子圖，只回傳增量（含去重後的 attempts、`review` 等）。
- **`max_attempts=4`** 與既有「為 planner 保留額度」語意不變；以 `tests/test_model_discovery.py`、`tests/test_graph.py` 等為回歸錨。

## 7. PostgresSaver（階段 2）

### 依賴與建表

- `langgraph-checkpoint-postgres` 釘版 `<2`，與現有 `langgraph>=1.2,<2` 相容。
- Saver 使用**獨立** autocommit 連線（遵循套件 `from_conn_string` 建議：`autocommit=True`、`row_factory=dict_row` 等）。
- **`setup()`** 在既有 migrate 服務路徑執行，不在 app 多副本啟動時競態建表。
- Checkpoint 表由 saver 建立，**不**手寫平行 DDL。

### 執行語意

- `thread_id = str(session_id)`。
- Allowlist（或等價）註冊：`RequirementItem`、`Message`、`Recommendation`、`Snapshot`、`Review`、`ModelAttempt` 等會進 checkpoint 的型別。
- 測試／CI：`LANGGRAPH_STRICT_MSGPACK=true` 下 round-trip。
- **一致性規則：** 若 checkpoint 所載業務 revision（或等價標記）**小於** DB 已提交 revision → 丟棄該 thread checkpoint，以 DB snapshot 重建後再 run。
- Session 結束／刪除：`delete_thread`；提供可呼叫的 prune／說明（排程可最小或文件化手動）。

### 與業務非原子

Checkpoint 與業務交易**不**要求原子。失敗時以業務表為準重建執行狀態。

## 8. 連線池與鎖（DB-8 最小）

- 平台熱路徑改用 `psycopg_pool.ConnectionPool`（或同等）；CLI／一次性 migrate 可用短連線。
- **`explore` 縮鎖：**
  1. 短讀／樂觀讀取業務狀態（可含 `state_version`）；
  2. LLM／graph `invoke` **不**持有列鎖；
  3. 寫回時短鎖或條件更新＋`state_version` 比對；衝突 → **409**（維持現有「場次忙碌」語意）。
- 同一 `thread_id` 不並行 run：由應用層串行／409 表達。

若需業務 migration（例如寫回冪等的 `turn_id` 唯一約束），接在 Batch A 的 `006` 之後編號；**不含**刪除 `lookup_offer`。

## 9. 錯誤處理摘要

| 情境 | 行為 |
|---|---|
| 本輪 `error` | 走 `fallback`；下輪 `reset_turn` 清除 |
| 併發 explore | 409 |
| Checkpoint 落後／損壞 | 丟棄 thread、以 DB 重建；日誌不含機密 |
| 池耗盡／DB 暫時失敗 | 503 |
| Migrate 時 `setup()` 失敗 | migrate 失敗退出；app 不帶半套 schema 上線 |

## 10. 測試計畫

### 單元（`InMemorySaver`）

- 上輪失敗後，下輪不受殘留 `error` 影響
- subgraph 下 `model_attempts` 不重複，總數 ≤ 4
- `LANGGRAPH_STRICT_MSGPACK=true` round-trip

### 整合（`TEST_PLATFORM_POSTGRES`）

- 新圖實例、同一 `thread_id` resume（模擬重啟）
- checkpoint revision 落後於 DB 時重建
- 連線池下 explore 衝突 → 409；LLM 期間不長持 `FOR UPDATE`

### 回歸

- 既有 graph／model discovery／session control／web 測試保持綠燈
- **不**在本批要求 interrupt 等待中新訊息／雙次 resume 測試（階段 3）

## 11. 驗收清單

- [ ] 文件允許執行用 checkpointer；業務表仍權威
- [ ] `reset_turn`＋truthiness 路由；殘留 `error` 測試通過
- [ ] 圖不在每個 view／explore 重建；依賴經 configurable／context
- [ ] `model_attempts` 去重；attempts ≤ 4；既有 discovery 回歸綠
- [ ] PostgresSaver 掛載；migrate 含 `setup()`；strict msgpack 通過
- [ ] checkpoint 落後於 DB → 重建
- [ ] 連線池用於平台熱路徑；explore 不在 LLM 期間長持 `FOR UPDATE`
- [ ] 單元＋可選 Postgres 整合測試通過
- [ ] 未引入 interrupt、未移除 `lookup_offer`、未換 HTTP server

## 12. 風險

| 風險 | 緩解 |
|---|---|
| 0–2 同批過大 | 嚴格分 commit；審查可分段 |
| Checkpoint 與業務非原子 | 業務權威＋revision 校驗 |
| `max_attempts` 回歸 | 先鎖住既有序列測試再抽 subgraph |
| LangGraph 1.2 context API | 對照 1.2 文件；必要時用 `configurable` |
| 縮鎖後偶發 409 | 維持客戶端語意；加整合測 |

## 13. 實作順序（給計畫用）

1. 文件改寫＋`reset_turn`＋路由 truthiness（可先 InMemory 測殘留 error）
2. Compile 一次＋configurable／context 注入
3. `ModelAttempt.id`＋reducer＋`review_graph`（回歸 max_attempts）
4. 連線池＋explore 縮鎖
5. PostgresSaver＋migrate `setup()`＋allowlist＋落後重建＋delete_thread
6. 整合測試與 DEVELOPMENT 說明
