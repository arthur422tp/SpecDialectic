# Messages 表拆分與 state schema 版本（DB-2／DB-3）設計

- **日期：** 2026-12-10
- **來源：** 《SpecDialectic 架構審查》DB-2、DB-3；階段 4 streaming 已合併（PR #7）
- **狀態：** 設計已核准，待實作計畫
- **前置：** 階段 0–4、ops 在 `main`；`discovery_sessions.state` 仍為整包 Session jsonb（含 messages）
- **後續：** 文件瘦身、OpenAPI 產品化、question_events／items 正規化（非本批）

## 1. 目標與範圍

把對話 **messages** 從 `discovery_sessions.state` jsonb 拆到獨立表，消除長對話每 turn 重寫整包的成本；並把 **blob／state schema 版本** 與 CAS 用的 `state_version` 分開，補升級路徑與明確錯誤（DB-3）。

### 納入

| 項目 | 內容 |
|---|---|
| 表 | 新 `discovery_messages`（append-only） |
| 瘦 state | `state` jsonb **不再**含 `snapshot.messages` |
| Schema 版本 | 新欄 `state_schema_version`；現行＝2；與 CAS `state_version` 分離 |
| Migration | `008`：建表、backfill、剝 messages、標 schema＝2（一次切乾淨） |
| 應用 | 讀取 hydrate 進既有 `Session`／`Snapshot.messages`；寫入只 INSERT 新增列 |
| 錯誤 | schema 過舊／過新給可讀中文，避免一律「資料格式有誤」 |
| 測試 | backfill、hydrate、append 寫入、CAS 409、schema 錯誤、回歸 |

### 刻意不做

- 雙讀過渡期（表＋jsonb fallback）
- 拆 `question_events`／items／event-sourcing
- 改 graph 公開 API 或 interrupt／SSE／CAS 語意
- Pilot 非 Postgres 路徑改持久化 messages
- 文件大瘦身、OpenAPI 產品化

### 作法

採 **Append-only messages 表＋瘦 state＋hydrate（作法 1）**：對 graph／前端維持 `Snapshot.messages`；僅改 Platform Postgres 讀寫與 migration。

## 2. 設計原則

1. **業務表仍權威**；checkpoint 只存執行狀態。
2. **Domain 形狀不變**：記憶體仍是 `Session`／`Snapshot.messages`。
3. **Append-only**：既有 message 列不更新、不刪（本批）；每 turn 只 INSERT 新增。
4. **`state_version`＝CAS**；**`state_schema_version`＝blob 形狀**；二者不得混用。
5. **一次遷移**：migrate 後 jsonb 無 messages；不做長期雙路徑。

## 3. 資料模型

### 3.1 `discovery_messages`

| 欄位 | 型別 | 說明 |
|---|---|---|
| `session_id` | uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE | |
| `id` | text NOT NULL | `Message.id` |
| `role` | text NOT NULL CHECK (`role` IN ('user','assistant')) | |
| `text` | text NOT NULL | |
| `turn_id` | text NOT NULL DEFAULT '' | |
| `sequence` | integer NOT NULL | hydrate 排序鍵 |
| `is_control` | boolean NOT NULL DEFAULT false | |
| `public_sources` | jsonb NOT NULL DEFAULT '[]' | |
| `created_at` | timestamptz NOT NULL DEFAULT now() | |

- PRIMARY KEY `(session_id, id)`
- UNIQUE `(session_id, sequence)`
- INDEX `(session_id, sequence)`

### 3.2 `discovery_sessions` 變更

- 新增 `state_schema_version integer NOT NULL DEFAULT 1`（migration 結束後列為 2）
- `state`：Session jsonb **不含** `snapshot.messages`（空 tuple／省略）
- `state_version`：維持樂觀鎖計數

### 3.3 權威與邊界

```text
Browser / ASGI
    → platform explore / perform
        → restore：sessions 列 + messages 列 → Session（hydrate）
        → graph（不變）
        → commit：瘦 state CAS 更新 + INSERT 新 messages（同 transaction）
```

## 4. 讀寫與 CAS

### 讀

1. 讀 `discovery_sessions`（`state`、`state_version`、`state_schema_version`）。
2. 檢查 schema（見 §5）；組出無 messages 的 `Session`。
3. `SELECT … FROM discovery_messages WHERE session_id = %s ORDER BY sequence`。
4. 轉成 `Message` 填入 `snapshot.messages`。
5. 後續 `restore_session`／view／interrupt 路徑不變。

### 寫（explore 且 snapshot 可能變更）

同一 transaction：

1. `export_session`；dump 前將 `snapshot.messages` 剝空再寫入 jsonb。
2. 相對載入前的訊息集合，對 **新增** id 做 `INSERT`（可一次多列：user／assistant／control）。
3. `UPDATE discovery_sessions SET state=…, state_version=expected+1, state_schema_version=現行, updated_at=now() WHERE id AND state_version=expected`。
4. `rowcount == 0` → rollback（含 message inserts）→ HTTP **409**。

只讀或不改 session 的 action：不寫 messages 表。

### 不變

- Explore：短讀 → LLM → CAS；不把模型呼叫包在長 `FOR UPDATE`。
- Interrupt／衍生 `lookup_offer`／SSE 契約不變。

## 5. Migration 與 schema 升級

### 5.1 `migrations/008_messages_and_schema_version.sql`

1. `CREATE TABLE discovery_messages …`
2. `ALTER TABLE discovery_sessions ADD COLUMN state_schema_version integer NOT NULL DEFAULT 1`
3. Backfill：自 `state->'snapshot'->'messages'` INSERT 各列（保留欄位語意）
4. 更新 `state`：去掉 `snapshot.messages`
5. `UPDATE discovery_sessions SET state_schema_version = 2`
6. 整份 migration 單一交易；異常 shape → **失敗中止**（不上半套）

### 5.2 執行期常數與錯誤

- `STATE_SCHEMA_VERSION = 2`（現行可讀寫形狀）
- `state_schema_version == 2`：正常
- `< 2`：明確錯誤（例：場次資料尚未遷移，請執行資料庫升級）——migrate 後理論不出現
- `> 2`：明確錯誤（例：場次資料版本過新，請升級應用程式）
- 讀取以 `state_schema_version` 為準；**不再**用 CAS `state_version` 與 `SESSION_VERSION` 地板充當 blob schema（既有 `restore_state` 對 `state_version` 的地板檢查改掉或刪除，避免與樂觀鎖計數混淆）
- Platform 映射上述錯誤為可讀中文，避免與一般 `ValueError` 一律「資料格式有誤」混淆
- jsonb 若仍殘留 `messages` 鍵：忽略，以表為準（migration 後不應殘留）

## 6. 測試要點

| 案例 | 期望 |
|---|---|
| Backfill | 舊 jsonb messages → 表列正確；jsonb 無 messages；`state_schema_version=2` |
| Hydrate | 順序＝`sequence`；`public_sources`／`is_control` 保留 |
| Append 寫入 | 兩輪 explore 只新增列；瘦 state 無 messages |
| CAS 衝突 | 409；無髒 message 列 |
| Schema 過舊／過新 | 明確錯誤字串 |
| 回歸 | 既有 interrupt、CAS、SSE／ASGI 測試仍過 |

## 7. 文件與風險

- 更新 `ARCHITECTURE`／`DEVELOPMENT`：messages 表權威、hydrate、schema 與 CAS 分離。
- **風險：** 一次切 migration；部署須先跑 008 再上新程式（或短停機）。Rollback 需能還原表＋jsonb 或接受只前進。
- **非目標：** 訊息編輯／刪除、跨 session 共用訊息、全文檢索索引優化。

## 8. 核准摘要

| 決策 | 選擇 |
|---|---|
| 範圍 | DB-2 + DB-3 |
| 遷移 | 一次 backfill 後 jsonb 不留 messages |
| Domain | 維持 hydrate 進 `Snapshot.messages` |
| Schema | 獨立欄 `state_schema_version` |
| 寫入 | Append-only INSERT，非每 turn 全量覆寫 |
| 不做 | 雙讀、event log、拆其他集合 |

## 9. 實作完成檢查

- [ ] `008` 建表、backfill、剝 messages、`state_schema_version=2`
- [ ] 讀路徑 hydrate；寫路徑 append + 瘦 state CAS
- [ ] schema 過舊／過新錯誤可讀
- [ ] 測試覆蓋 §6；既有回歸綠
- [ ] 文件已說明表權威與版本分離
- [ ] 未做 question_events 拆分／文件大瘦身
