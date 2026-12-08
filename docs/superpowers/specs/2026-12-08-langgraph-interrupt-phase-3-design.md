# LangGraph 階段 3（lookup／confirm interrupt）設計

- **日期：** 2026-12-08
- **來源：** 《SpecDialectic 架構審查與 LangGraph 改造計畫》§5.3–5.6 階段 3；薄驗證 0–2 已通過後續項
- **狀態：** 設計已核准，待實作計畫
- **前置：** 階段 0–2（PostgresSaver、compile-once、`reset_turn`、pool／CAS）已在 main
- **後續：** 階段 4（streaming／換 HTTP server）、messages 表拆分、文件瘦身

## 1. 目標與範圍

用 LangGraph `interrupt` 取代手刻搜尋批准與完成確認，讓 turn 內人機閘門可正確 resume、在新訊息時放棄 pending、並拒絕對同一 interrupt 的第二次 resume。業務表（`discovery_sessions` 等）仍為權威；checkpoint 只保存執行狀態。

### 納入

| 項目 | 內容 |
|---|---|
| `lookup_gate` | review finding 需 `public_lookup` 時進入；同一 turn 內 interrupt；approve／skip 後再依 verdict 路由 |
| `confirm_gate` | `commit_turn` → `render_response` 之後，若 `status == awaiting_confirmation` 則 interrupt；payload 綁 `Recommendation(turn_id, revision)` |
| 適配層 | 既有 `lookup`／`skip_lookup`／`confirm` action 對應 `Command(resume=…)`；客戶端幾乎不改 |
| 衍生 `lookup_offer` | session JSON 仍回 `lookup_offer`（由 pending interrupt／圖狀態算出）；**DB 欄位移除** |
| Migration | `007`：`ALTER TABLE discovery_sessions DROP COLUMN lookup_offer`（`006` 已占用） |
| 降級 | checkpoint 遺失時 confirm 走既有 `DiscoveryGraph.confirm` |
| 文件 | 允許 turn 內 interrupt；維持 no long-running *run*；更新 ROADMAP／ARCHITECTURE／DEVELOPMENT 等 |
| 測試 | 新訊息放棄 pending；雙次 resume 第二次拒；lookup／confirm 路徑；降級；0–2 回歸 |

### 刻意不做

- 階段 4：streaming、更換 HTTP server（FastAPI／Starlette／SSE）
- 將 pause／stop 改成 interrupt（維持圖外 control event）
- 改變前端按鈕／action 名稱與主要 payload 形狀（除 DB 欄位消失外，API 仍回衍生 `lookup_offer`）
- messages 表拆分、文件大瘦身

### 作法

採**審查拓樸直譯（作法 A）**：圖內閘門 node + web／platform 適配；不長期保留「手刻閘門 + interrupt」雙路徑。

## 2. 設計原則

1. **一 turn 仍是一次 run；一 session 是一個 thread**（`thread_id = session_id`）。interrupt 只用於 turn 內人批准，不把整個 session 變成單一長時間 run。
2. **業務表權威；checkpoint 是執行狀態。** 不用 checkpoint 取代 `state` jsonb。
3. **閘門 node 無副作用：** 只 `interrupt(...)` 與回傳；lookup 執行、標記 `completed` 等放在後續 node，且冪等（審查坑 2）。
4. **客戶端語意穩定：** action 名稱與主要欄位維持；後端改為 resume。
5. **pause／stop 不進 interrupt：** 由使用者指令觸發，維持圖外。

## 3. 圖拓樸

```text
review_graph ─┬─ finding 需 public_lookup ──► lookup_gate (interrupt)
              │                                    │ resume approve/skip
              │                                    ▼
              │                         （approve → lookup_public_information）
              │                                    ▼
              └─ 否則依 verdict ────────────────► plan / compose / blockers / fallback
                                                    ▼
                                              commit_turn → render_response
                                                    │
                         status == awaiting_confirmation? ──yes──► confirm_gate → END
                                                    │ no
                                                   END
```

### Lookup

- **進入條件：** 與現行 `after_review` 相同語意（`public_lookup` finding、attempts 上限、verdict 為 continue／converged 等既有守衛）。
- **刪除：** `offer_public_lookup` node、`public_lookup_status == "offered"` 作為持久邀請的手刻路徑。
- **Resume：** `approve` → 執行 `lookup_public_information` 再依 `review.verdict` 路由；`skip` → 不查詢，直接依 verdict 路由。
- **衍生 offer：** pending lookup interrupt 時，API 的 `lookup_offer` 對應本輪可用的 turn 識別（與現行前端比對語意相容）。

### Confirm

- **位置：** `commit_turn` → `render_response` **之後**（回覆先 commit 才發布；使用者先看到摘要）。
- **Interrupt payload：** `Recommendation(turn_id, revision)`。
- **Resume：** 值與最新 recommendation 相符才標記完成；不符則拒絕。
- **與 `graph.confirm`：** 保留為 checkpoint 遺失／無 pending interrupt 時的降級路徑；行為仍為「必須匹配最新 recommendation」。

### 控制事件

- `reset_turn` 後 pause／stop 仍走既有 control 邊，不經過 lookup／confirm gate。
- 新 `message`：對同一 thread 開新 turn；pending interrupt 放棄，舊 lookup／confirm 邀請失效。

## 4. 適配層與持久化

### Pilot／platform action

| Action | 行為 |
|---|---|
| `lookup`／`skip_lookup` | 校驗請求中的 `lookup_offer` 與衍生值一致後 `Command(resume=…)` |
| `confirm` | 校驗 `recommendation`；優先 resume confirm interrupt；否則降級 `DiscoveryGraph.confirm` |
| `message` | 放棄／覆蓋 pending interrupt 後正常 `invoke` |
| `pause`／`resume`／其餘 | 維持現行圖外語意 |

Platform 寫回 `discovery_sessions` 時不再寫 `lookup_offer`；`state_version` CAS 與 explore 短鎖策略維持階段 2 行為。

### Migration 007

```sql
ALTER TABLE discovery_sessions DROP COLUMN IF EXISTS lookup_offer;
```

應用程式與測試中所有列舉／寫入該欄的路徑一併删除。

## 5. 錯誤與邊界

| 情況 | 行為 |
|---|---|
| `lookup_offer` 不符／無 pending | 既有「邀請已失效」類錯誤 |
| `recommendation` 不符 | 既有「草稿已更新」類錯誤 |
| 同一 interrupt 第二次 resume | 拒絕（非靜默成功） |
| interrupt 等待中新訊息 | pending 放棄；以新 turn 為準 |
| confirm 時 checkpoint 遺失 | 降級 `graph.confirm`（DB snapshot 仍為 `awaiting_confirmation`） |
| 閘門 node 重跑 | 無副作用；後續 node 冪等 |

## 6. 文件變更

| 位置 | 變更 |
|---|---|
| `docs/ROADMAP.md` | interrupt／resume gate 標為本階段落地，不再「仍留待之後」 |
| `docs/ARCHITECTURE.md` | turn 內 interrupt 允許；維持 no long-running *run*、業務表權威 |
| `docs/DESIGN_DECISIONS.md` | 視需要更新／新增 DD：turn 內 interrupt ≠ 長時間 session run |
| `docs/DEVELOPMENT.md` | 衍生 `lookup_offer`、resume 行為、confirm 降級、相關測試指令 |
| `src/discovery/graph.py` docstring | 記載 lookup／confirm interrupt 與降級 |

不在本批重寫無關研究編號文件或做 DOC-6 大瘦身。

## 7. 測試計畫

### 單元（`InMemorySaver`）

- lookup approve／skip 後路由正確
- confirm：render 後 interrupt；resume 後 `completed` 且 recommendation 相符
- 新訊息放棄 pending interrupt（lookup 與 confirm）
- 同一 interrupt 雙次 resume，第二次拒絕
- checkpoint 遺失（或無 pending）時 confirm 降級成功／錯誤語意正確

### 整合（`TEST_PLATFORM_POSTGRES`）

- 既有 platform／checkpoint 路徑仍綠；migration 007 後無 `lookup_offer` 欄位
- （可選）跨重啟：pending confirm interrupt 可 resume；遺失 checkpoint 時降級

### 回歸

- 階段 0–2：`reset_turn`、attempts ≤ 4、strict msgpack、stale checkpoint 重建、pool／CAS
- 前端既有 action 契約（`lookup_offer`／`recommendation` 欄位仍存在於 JSON）

## 8. 驗收清單

- [ ] `lookup_gate`／`confirm_gate` 僅 interrupt＋回傳；副作用在後續 node
- [ ] 已移除 `offer_public_lookup` 與 DB `lookup_offer`（migration 007）
- [ ] session JSON 仍回衍生 `lookup_offer`；前端既有按鈕可用
- [ ] `lookup`／`skip_lookup`／`confirm` 經 resume；pause／stop 仍圖外
- [ ] 新訊息放棄 pending；雙次 resume 第二次拒
- [ ] checkpoint 遺失時 confirm 降級可用
- [ ] 文件已允許 turn 內 interrupt；未引入 streaming／換 HTTP server
- [ ] 單元＋既有 Postgres opt-in 回歸綠

## 9. 風險

| 風險 | 緩解 |
|---|---|
| interrupt 重跑造成雙重 lookup／雙重完成 | gate 無副作用；後續 node 冪等；測試覆蓋 |
| 客戶端仍比對 `lookup_offer` 但衍生規則漂移 | 單一函式計算衍生值；與 resume 校驗共用 |
| confirm 在 commit 後 interrupt，重啟後狀態難懂 | DB 已是 `awaiting_confirmation`；降級 `graph.confirm`；文件說明 |
| 與階段 2 CAS／短鎖互動 | 不改 explore 鎖策略；resume 走既有 session 寫入路徑 |
| 一次改兩閘門過大 | 計畫內分 commit：文件 → lookup → confirm → migration／清理 → 適配／測試 |

## 10. 實作順序（給計畫用）

1. 文件改寫（允許 interrupt；ROADMAP／ARCHITECTURE／DEVELOPMENT）
2. `lookup_gate` + 移除 `offer_public_lookup`；lookup resume 適配；衍生 `lookup_offer`
3. `confirm_gate`（render 後）+ confirm resume；保留 `graph.confirm` 降級
4. Migration 007 與 platform／測試去欄位
5. 新訊息放棄 pending、雙次 resume、降級與 0–2 回歸測試
6. 全量驗收
