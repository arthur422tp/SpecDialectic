# Items 表正規化設計

- **日期：** 2026-12-11
- **來源：** messages（`008`）與 question_events（`009`）後續；瘦化 `discovery_sessions.state`
- **狀態：** 設計已核准，實作完成
- **前置：** `STATE_SCHEMA_VERSION = 3`；`discovery_messages`／`discovery_question_events` 已為權威；`snapshot.items` 仍在 jsonb
- **後續：** OpenAPI 產品化、DOC-9、item history（非本批）；產品功能擴張凍結至 M2 證據

## 1. 目標與範圍

把現行草稿中的 **`RequirementItem` 列** 從 `discovery_sessions.state` jsonb 拆到 `discovery_items`，字串 notes 暫留 jsonb；對 graph／前端維持 `Snapshot.items`。

### 納入

| 項目 | 內容 |
|---|---|
| 表 | 新 `discovery_items`（每 turn replace-set 對齊） |
| 瘦 state | jsonb `snapshot.items` **只留字串 notes** |
| Schema 版本 | `state_schema_version` 現行＝**4** |
| Migration | `010`：建表、backfill typed items、剝物件、標 schema＝4 |
| 應用 | 讀取 hydrate typed＋notes；寫入 DELETE＋INSERT 對齊 |
| 文件／測試 | DEVELOPMENT／ARCHITECTURE；unittest／ruff |

### 刻意不做

- Item history／event-sourcing
- 雙讀過渡
- 改 graph API、interrupt／SSE／CAS 409、`handoffs.items` jsonb
- Pilot 非 Postgres 路徑改持久化 items
- OpenAPI、DOC-9、再開下一輪 schema 拆分

### 作法

採 **replace-set items 表＋notes 暫留 jsonb＋hydrate**：每 explore commit `DELETE` 該 session 全部 item 列後再 `INSERT` 現行 typed items（`sequence` 0..n-1）。

## 2. 設計原則

1. **業務表仍權威**（現行草稿 items）；checkpoint 只存執行狀態。
2. **Domain 形狀不變**：`Snapshot.items` 仍為 `RequirementItem | str`。
3. **對齊 snapshot，不做歷史**：本批不以 append-only 保留舊 item 版本。
4. **`state_version`＝CAS**；**`state_schema_version`＝blob 形狀**。
5. **一次遷移**：migrate 後 jsonb 無 typed item 物件。

## 3. 資料模型

### 3.1 `discovery_items`

| 欄位 | 型別 | 說明 |
|---|---|---|
| `session_id` | uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE | |
| `id` | text NOT NULL | `RequirementItem.id` |
| `category` | text NOT NULL | |
| `content` | text NOT NULL | |
| `source` | text NOT NULL | |
| `stance` | text NOT NULL | |
| `verification` | text NOT NULL | |
| `revision` | integer NOT NULL | |
| `payload` | jsonb NOT NULL DEFAULT '{}' | 其餘欄位 |
| `sequence` | integer NOT NULL | hydrate 排序 |
| `created_at` | timestamptz NOT NULL DEFAULT now() | |

- PRIMARY KEY `(session_id, id)`
- UNIQUE `(session_id, sequence)`
- INDEX `(session_id, sequence)`

**Lifted keys（出 payload）：** `id`, `category`, `content`, `source`, `stance`, `verification`, `revision`。

### 3.2 notes 與 handoff

- 字串 notes 留在 `snapshot.items` jsonb，hydrate 時接在 typed items 之後。
- `handoffs.items` 仍為送審快照 jsonb，本批不改。

## 4. 應用層

| 函式／常數 | 行為 |
|---|---|
| `STATE_SCHEMA_VERSION = 4` | 現行可讀寫形狀 |
| `session_state_for_persist` | 清 messages／events；items 只留字串 |
| `items_from_rows`／`hydrate` | 依 sequence 組 typed，再附 notes |
| `sync_items` | DELETE session 列後 INSERT 現行 typed |
| `fetch_item_rows` | SELECT ORDER BY sequence |

## 5. Migration `010_items_and_schema_version.sql`

1. `CREATE TABLE discovery_items (...)`
2. 從 jsonb items 中 **物件** backfill；`sequence = ordinality - 1`（僅計物件列或依陣列序只插入物件）
3. jsonb items 改為只含字串元素
4. `state_schema_version = 4` 與 DEFAULT 4

## 6. 完成檢查

- [x] `010` 建表、backfill、剝 typed items、`state_schema_version=4`
- [x] Platform restore／commit hydrate＋replace-set sync
- [x] Domain／API／interrupt／SSE／CAS／handoff jsonb 未改
- [x] 文件已說明表權威與 schema 4
- [x] 未做 item history／OpenAPI／雙讀
