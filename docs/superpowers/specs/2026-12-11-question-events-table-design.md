# Question events 表拆分設計

- **日期：** 2026-12-11
- **來源：** 《SpecDialectic 架構審查》messages 後續；DOC-8（PR #11）已合併；messages 表拆分（DB-2／DB-3，migration `008`）已在 `main`
- **狀態：** 設計已核准，待實作計畫
- **前置：** `STATE_SCHEMA_VERSION = 2`；`discovery_messages` 已為對話權威；`snapshot.question_events` 仍在 `discovery_sessions.state` jsonb
- **後續：** items 正規化、OpenAPI 產品化、DOC-9（非本批）

## 1. 目標與範圍

把 **`question_events`** 從 `discovery_sessions.state` jsonb 拆到獨立 append-only 表，消除事件史與整包 state 綁死重寫；對 graph／前端維持 `Snapshot.question_events`。

### 納入

| 項目 | 內容 |
|---|---|
| 表 | 新 `discovery_question_events`（append-only） |
| 瘦 state | `state` jsonb **不再**含 `snapshot.question_events` |
| Schema 版本 | `state_schema_version` 現行＝**3**；與 CAS `state_version` 分離 |
| Migration | `009`：建表、backfill、剝 events、標 schema＝3（一次切乾淨） |
| 應用 | 讀取 hydrate 進既有 `Session`／`Snapshot.question_events`；寫入只 INSERT 新增列 |
| 錯誤 | schema 過舊／過新給可讀中文（沿用 `UnsupportedStateSchema`） |
| 文件／測試 | DEVELOPMENT／ARCHITECTURE persistence 說明；backfill／hydrate／append／CAS／schema／回歸 |

### 刻意不做

- 拆 `items`／完整 event-sourcing
- 雙讀過渡期（表＋jsonb fallback）
- 改 graph 公開 API 或 interrupt／SSE／CAS HTTP 409 語意
- Pilot 非 Postgres 路徑改持久化 question_events
- OpenAPI、DOC-9

### 作法

採 **Append-only question_events 表＋瘦 state＋hydrate（作法 1）**：對 graph／前端維持 `Snapshot.question_events`；僅改 Platform Postgres 讀寫與 migration。與 messages（`008`）同一模式。

## 2. 設計原則

1. **業務表仍權威**；checkpoint 只存執行狀態。
2. **Domain 形狀不變**：記憶體仍是 `Session`／`Snapshot.question_events`（`QuestionEvent` dataclass 不變）。
3. **Append-only**：既有 event 列不更新、不刪（本批）；每 turn 只 INSERT 新增。
4. **`state_version`＝CAS**；**`state_schema_version`＝blob 形狀**；二者不得混用。
5. **一次遷移**：migrate 後 jsonb 無 `question_events`；不做長期雙路徑。

## 3. 資料模型

### 3.1 `discovery_question_events`

| 欄位 | 型別 | 說明 |
|---|---|---|
| `session_id` | uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE | |
| `id` | text NOT NULL | `QuestionEvent.id` |
| `turn_id` | text NOT NULL DEFAULT '' | |
| `message_id` | text NOT NULL DEFAULT '' | |
| `text` | text NOT NULL | |
| `target_item_id` | text NULL | |
| `sequence` | integer NOT NULL | hydrate 排序鍵 |
| `created_at` | timestamptz NOT NULL DEFAULT now() | |

- PRIMARY KEY `(session_id, id)`
- UNIQUE `(session_id, sequence)`
- INDEX `(session_id, sequence)`

### 3.2 `discovery_sessions` 變更

- `state`：Session jsonb **不含** `snapshot.question_events`（空 tuple／省略）
- `state_schema_version`：migrate 後全部為 **3**
- `state_version`：維持樂觀鎖計數

### 3.3 權威與邊界

```text
Browser / ASGI
    → platform explore / perform
        → restore：sessions 列 + messages 列 + question_events 列 → Session（hydrate）
        → graph（不變）
        → commit：瘦 state CAS 更新 + INSERT 新 messages + INSERT 新 question_events（同 transaction）
```

## 4. 應用層

在 `session_persistence`（或緊鄰模組）延續 messages 模式：

| 函式／常數 | 行為 |
|---|---|
| `STATE_SCHEMA_VERSION = 3` | 現行可讀寫形狀 |
| `require_state_schema` | `<3`／`>3`／非 int → `UnsupportedStateSchema`（既有中文訊息語意） |
| `session_state_for_persist` | dump 後清 `snapshot.messages` **與** `snapshot.question_events` |
| `question_events_from_rows`／`hydrate` | 依 `sequence` 組回 `tuple[QuestionEvent, ...]`，寫入 snapshot |
| `new_question_events(before, after)` | 以 `id` 差集取新增 |
| `fetch_question_event_rows`／`insert_question_events` | SELECT／INSERT |

`platform_web` restore／commit 路徑併入 events hydrate 與 append；**不改** interrupt／SSE／CAS 409 語意。

## 5. Migration `009_question_events_and_schema_version.sql`

1. `CREATE TABLE discovery_question_events (... )`
2. 從 `discovery_sessions.state->'snapshot'->'question_events'` backfill 列；`sequence` 用 `jsonb_array_elements_with_ordinality` 的 **`ordinality - 1`（0-based）**，與 `Message.sequence` 預設從 0 起對齊。`QuestionEvent` domain 無 sequence 欄，排序鍵僅存於表。
3. `jsonb_set(state, '{snapshot,question_events}', '[]'::jsonb, true)`（有 snapshot 的列）
4. `UPDATE discovery_sessions SET state_schema_version = 3`
5. `ALTER ... ALTER COLUMN state_schema_version SET DEFAULT 3`

無雙讀：應用升級後只認 schema 3。

## 6. 文件

| 位置 | 變更 |
|---|---|
| `docs/DEVELOPMENT.md` | question_events 表權威；schema 3；與 messages 同 hydrate／append 模式 |
| `docs/ARCHITECTURE.md`（persistence／權威段） | 對話 messages + question_events 表權威；items 仍可暫留 blob（本批） |
| `docs/internal/DESIGN_DECISIONS.md` | 短 DD：question_events 表權威；schema 3 與 CAS 分離 |

不強制重寫無關研究文件。

## 7. 驗證

- backfill 後表列正確；jsonb `question_events` 為空；`state_schema_version=3`
- hydrate 還原與 commit 前記憶體一致
- 每 turn 只 INSERT 新增 events；CAS 衝突仍 409
- schema too_old／too_new 可讀中文
- messages 路徑回歸綠；interrupt／SSE 行為不因本批改變
- `uv run python -m unittest discover -s tests` 綠；有 Postgres 時跑 opt-in suite

## 8. 風險

| 風險 | 緩解 |
|---|---|
| hydrate 漏接導致模型看不到 previous_questions | 單一 hydrate 路徑；測試覆蓋 restore |
| sequence 與訊息順序錯位 | backfill 依原陣列；append 用 after 相對 before 的新增順序 |
| 與 messages 同 transaction 失敗半套 | 維持單一 commit transaction（既有 explore 寫入邊界） |
| 誤拆 items | 範圍守門；完成檢查列刻意不做 |

## 9. 完成檢查

- [ ] `009` 建表、backfill、剝 events、`state_schema_version=3`
- [ ] Platform restore／commit hydrate＋append-only events
- [ ] Domain／API／interrupt／SSE／CAS 語意未改
- [ ] 文件已說明表權威與 schema 3
- [ ] 未做 items 拆分／OpenAPI／雙讀
