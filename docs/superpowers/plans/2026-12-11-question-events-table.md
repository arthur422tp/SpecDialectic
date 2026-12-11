# Question Events Table Split Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist `Snapshot.question_events` in append-only `discovery_question_events`, keep slim `discovery_sessions.state` without those events, and bump `state_schema_version` to 3 — without changing graph／API／interrupt／SSE／CAS 409 semantics or splitting items.

**Architecture:** Mirror messages (`008`): Platform restore hydrates `question_events` from the new table; commit strips events from the jsonb dump, CAS-updates the session row, and INSERTs only new event rows in the same transaction (alongside messages). Domain `QuestionEvent`／`Snapshot.question_events` stay unchanged. Migration `009` backfills then strips in one shot.

**Tech Stack:** Python 3.11, unittest (`uv run python -m unittest …`), PostgreSQL／psycopg, existing Pydantic `TypeAdapter(Session)`, Docker Compose migrate job.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-11-question-events-table-design.md`
- **Append-only** event rows; no update／delete of existing events this batch
- **Hydrate** into existing `Snapshot.question_events`; do not change graph public API
- `state_version` = CAS only; `state_schema_version` = blob shape; `STATE_SCHEMA_VERSION = 3`
- Migration is **one-shot** (no dual-read); jsonb must not keep `question_events` after `009`
- `sequence` on backfill／append: **0-based**; backfill uses `ordinality - 1`; append uses `len(before_events) + index` for newly inserted events in `after` order
- Tests: **unittest** via `uv run python -m unittest …` (not pytest)
- Branch／worktree: `feat/question-events-items` at `/Users/arthuryu/requirments_asking/.worktrees/feat/question-events-items`
- Commit after each task; push／PR only when the human asks
- Do **not** split `items`; do **not** change interrupt／SSE／CAS HTTP 409 meaning
- Pilot in-memory path unchanged (no Postgres question_events table there)

## File map

| File | Responsibility |
|---|---|
| `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, `docs/internal/DESIGN_DECISIONS.md` | Document events table authority; schema 3 |
| `src/discovery/session_persistence.py` | Schema=3; strip events; row↔QuestionEvent; diff; INSERT／fetch |
| `src/discovery/platform_web.py` | `restore_state`／`load_session`／explore commit wiring |
| `migrations/009_question_events_and_schema_version.sql` | Create table, backfill, strip jsonb events, set schema=3 |
| `tests/test_session_persistence.py` | Unit tests for event helpers + schema gate |
| `tests/test_platform_messages.py`／`test_platform_pool_locks.py`／`test_graph_cache.py`／`test_checkpointing.py` | Bump fixtures `state_schema_version` 2→3 where they assert current schema |
| `tests/test_platform_postgres.py` | Opt-in: after migrate, events in table; jsonb empty; schema=3 |

---

### Task 1: Documentation unlock

**Files:**
- Modify: `docs/ARCHITECTURE.md`（§6.1／committed domain state 段）
- Modify: `docs/DEVELOPMENT.md`（platform／CAS／`state_schema_version` 段，約 L327–336）
- Modify: `docs/internal/DESIGN_DECISIONS.md`（新增 DD-032 短列）

**Interfaces:**
- Produces: docs that allow question_events-table persistence and schema 3; still forbid items split this batch

- [ ] **Step 1: Edit authoritative docs**

In `ARCHITECTURE.md` near the `discovery_messages` sentence: also state that committed `question_events` live in `discovery_question_events` (append-only); slim `state` omits the event list; loads hydrate into `Snapshot.question_events`. Note items may still remain in the blob this batch.

In `DEVELOPMENT.md`: update current schema value to `3` after migration `009_question_events_and_schema_version.sql`; document that `009` creates `discovery_question_events`, backfills, strips `snapshot.question_events`, sets schema=3; explore commit also append-only INSERTs new question_event rows with messages in the same transaction.

In `DESIGN_DECISIONS.md`, add:

```markdown
| DD-032 | Committed question_events authoritative in `discovery_question_events`; schema 3; items remain in session jsonb this batch | accepted — ARCHITECTURE §6.1; DEVELOPMENT platform persistence |
```

- [ ] **Step 2: Grep edited files**

```bash
rg -n "question_events|discovery_question_events|state_schema_version|schema.?3|009" docs/ARCHITECTURE.md docs/DEVELOPMENT.md docs/internal/DESIGN_DECISIONS.md
```

Expected: edited spots describe events table + schema 3.

- [ ] **Step 3: Commit**

```bash
git add docs/ARCHITECTURE.md docs/DEVELOPMENT.md docs/internal/DESIGN_DECISIONS.md
git commit -m "$(cat <<'EOF'
docs: allow question_events table and schema version 3

EOF
)"
```

---

### Task 2: Persistence helpers + schema gate (TDD)

**Files:**
- Modify: `src/discovery/session_persistence.py`
- Modify: `tests/test_session_persistence.py`
- Modify: `src/discovery/platform_web.py`（僅在本 task 需要時調整 `restore_state` 簽名預留；完整 wiring 可留 Task 4——本 task 以 helpers 為主，並把 `STATE_SCHEMA_VERSION` 升到 3，讓既有 `require_state_schema` 測試跟著常數走）

**Interfaces:**
- Produces:
  - `STATE_SCHEMA_VERSION: int = 3`
  - `question_events_from_rows(rows: Iterable[Mapping]) -> tuple[QuestionEvent, ...]`
  - `hydrate_session(session, message_rows=(), question_event_rows=()) -> Session` — 既有 messages hydrate；另以 `replace` 寫入 `snapshot.question_events`
  - `session_state_for_persist` — 清 `snapshot.messages` **與** `snapshot.question_events` 為 `[]`
  - `new_question_events(before, after) -> tuple[QuestionEvent, ...]` — by `id` set difference, preserve `after` order
  - `fetch_question_event_rows(db, session_id)` / `insert_question_events(db, session_id, events, *, start_sequence: int)` — INSERT uses `start_sequence + i` for each event in order

- [ ] **Step 1: Write failing unit tests**

Extend `tests/test_session_persistence.py`:

```python
from discovery.session_persistence import (
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    hydrate_session,
    messages_from_rows,
    new_messages,
    new_question_events,
    question_events_from_rows,
    require_state_schema,
    session_state_for_persist,
)
from discovery.state import Message, QuestionEvent, Session, Snapshot


class RequireStateSchemaTests(unittest.TestCase):
    def test_current_schema_ok(self):
        require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION})

    def test_too_old(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": 2})
        self.assertEqual(ctx.exception.code, "too_old")

    def test_too_new(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION + 1})
        self.assertEqual(ctx.exception.code, "too_new")

    def test_invalid_type(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": "3"})
        self.assertEqual(ctx.exception.code, "invalid")


class QuestionEventRoundTripTests(unittest.TestCase):
    def test_question_events_from_rows_orders_by_sequence(self):
        rows = [
            {
                "id": "b", "turn_id": "t1", "message_id": "m2", "text": "second",
                "target_item_id": None, "sequence": 1,
            },
            {
                "id": "a", "turn_id": "t1", "message_id": "m1", "text": "first",
                "target_item_id": "item-1", "sequence": 0,
            },
        ]
        events = question_events_from_rows(rows)
        self.assertEqual([e.id for e in events], ["a", "b"])
        self.assertEqual(events[0].target_item_id, "item-1")

    def test_hydrate_replaces_snapshot_question_events(self):
        session = Session(snapshot=Snapshot(
            question_events=(QuestionEvent("x", "t", "m", "old", None),),
        ))
        rows = [{
            "id": "n", "turn_id": "t", "message_id": "m", "text": "new",
            "target_item_id": None, "sequence": 0,
        }]
        out = hydrate_session(session, question_event_rows=rows)
        self.assertEqual([e.id for e in out.snapshot.question_events], ["n"])

    def test_persist_strips_question_events(self):
        session = Session(snapshot=Snapshot(
            messages=(Message("m1", "user", "hello", sequence=0),),
            question_events=(QuestionEvent("q1", "t", "m1", "why?", None),),
            revision=3,
        ))
        payload = session_state_for_persist(session)
        self.assertEqual(payload["snapshot"]["messages"], [])
        self.assertEqual(payload["snapshot"]["question_events"], [])
        self.assertEqual(payload["snapshot"]["revision"], 3)

    def test_new_question_events_appends_only(self):
        before = (QuestionEvent("a", "t", "m1", "one", None),)
        after = (
            QuestionEvent("a", "t", "m1", "one", None),
            QuestionEvent("b", "t", "m2", "two", "item-1"),
        )
        self.assertEqual([e.id for e in new_question_events(before, after)], ["b"])
```

Keep existing message tests; update any that assume `STATE_SCHEMA_VERSION == 2` for `too_old` input (use `2` as too_old when current is 3). Update `test_hydrate_replaces_snapshot_messages` call style if `hydrate_session` gains keyword-only event rows — positional `message_rows` must still work.

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run python -m unittest tests.test_session_persistence -v
```

Expected: FAIL — missing `question_events_from_rows`／`new_question_events` and／or schema still 2／persist not stripping events.

- [ ] **Step 3: Minimal implementation in `session_persistence.py`**

```python
from .state import Message, QuestionEvent, Session

STATE_SCHEMA_VERSION = 3

def question_events_from_rows(rows: Iterable[Mapping]) -> tuple[QuestionEvent, ...]:
    ordered = sorted(rows, key=lambda row: int(row["sequence"]))
    return tuple(
        QuestionEvent(
            id=row["id"],
            turn_id=row.get("turn_id") or "",
            message_id=row.get("message_id") or "",
            text=row["text"],
            target_item_id=row.get("target_item_id"),
        )
        for row in ordered
    )

def hydrate_session(session: Session, message_rows: Iterable[Mapping] = (), question_event_rows: Iterable[Mapping] = ()) -> Session:
    messages = messages_from_rows(message_rows)
    events = question_events_from_rows(question_event_rows)
    return replace(
        session,
        snapshot=replace(session.snapshot, messages=messages, question_events=events),
    )

def session_state_for_persist(session: Session) -> dict:
    payload = SESSION.dump_python(session, mode="json")
    snapshot = dict(payload.get("snapshot") or {})
    snapshot["messages"] = []
    snapshot["question_events"] = []
    payload["snapshot"] = snapshot
    return payload

def new_question_events(before: tuple[QuestionEvent, ...], after: tuple[QuestionEvent, ...]) -> tuple[QuestionEvent, ...]:
    seen = {event.id for event in before}
    return tuple(event for event in after if event.id not in seen)

def fetch_question_event_rows(db, session_id):
    result = db.execute(
        """SELECT id, turn_id, message_id, text, target_item_id, sequence
           FROM discovery_question_events WHERE session_id = %s ORDER BY sequence""",
        (session_id,),
    )
    return list(result.fetchall())

def insert_question_events(db, session_id, events: tuple[QuestionEvent, ...], *, start_sequence: int) -> None:
    for offset, event in enumerate(events):
        db.execute(
            """INSERT INTO discovery_question_events
               (session_id, id, turn_id, message_id, text, target_item_id, sequence)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (
                session_id,
                event.id,
                event.turn_id,
                event.message_id,
                event.text,
                event.target_item_id,
                start_sequence + offset,
            ),
        )
```

- [ ] **Step 4: Run unit tests**

```bash
uv run python -m unittest tests.test_session_persistence -v
```

Expected: PASS for this module. Other modules still hardcoding schema `2` may fail later — fix in Task 4／5, not here unless this run imports them.

- [ ] **Step 5: Commit**

```bash
git add src/discovery/session_persistence.py tests/test_session_persistence.py
git commit -m "$(cat <<'EOF'
feat: add question_events persistence helpers and schema 3 gate

EOF
)"
```

---

### Task 3: Migration `009`

**Files:**
- Create: `migrations/009_question_events_and_schema_version.sql`
- Modify: `tests/test_platform_messages.py`（若有 assert migration SQL／DEFAULT 2 的測試，改為涵蓋 009／DEFAULT 3；或新增對 009 檔案的字串檢查）
- Modify: `tests/test_platform_postgres.py`（opt-in：表存在、schema default 3、backfill 行為——有環境才跑）

**Interfaces:**
- Produces: after `migrate()`, every session has `state_schema_version = 3`, `discovery_question_events` rows for prior jsonb events, and `state->snapshot->question_events` is `[]`

- [ ] **Step 1: Failing check that 009 exists／mentions table**

Add or extend a small unittest that reads `migrations/009_question_events_and_schema_version.sql` and asserts it contains `discovery_question_events`, `state_schema_version = 3`, and `jsonb_array_elements_with_ordinality` (or `ordinality - 1`).

Run that test — expect FAIL (file missing).

- [ ] **Step 2: Write migration**

Create `migrations/009_question_events_and_schema_version.sql`:

```sql
CREATE TABLE discovery_question_events (
    session_id uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE,
    id text NOT NULL,
    turn_id text NOT NULL DEFAULT '',
    message_id text NOT NULL DEFAULT '',
    text text NOT NULL,
    target_item_id text NULL,
    sequence integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, sequence)
);
CREATE INDEX discovery_question_events_session_sequence_idx
    ON discovery_question_events (session_id, sequence);

INSERT INTO discovery_question_events (
    session_id, id, turn_id, message_id, text, target_item_id, sequence
)
SELECT
    s.id,
    ev.elem->>'id',
    COALESCE(ev.elem->>'turn_id', ''),
    COALESCE(ev.elem->>'message_id', ''),
    COALESCE(ev.elem->>'text', ''),
    ev.elem->>'target_item_id',
    (ev.ordinality - 1)::integer
FROM discovery_sessions AS s
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(s.state->'snapshot'->'question_events', '[]'::jsonb)
) WITH ORDINALITY AS ev(elem, ordinality)
WHERE s.state IS NOT NULL
  AND jsonb_typeof(s.state->'snapshot'->'question_events') = 'array'
  AND jsonb_array_length(s.state->'snapshot'->'question_events') > 0
  AND COALESCE(ev.elem->>'id', '') <> '';

UPDATE discovery_sessions
SET state = jsonb_set(state, '{snapshot,question_events}', '[]'::jsonb, true)
WHERE state IS NOT NULL
  AND state ? 'snapshot';

UPDATE discovery_sessions SET state_schema_version = 3;

ALTER TABLE discovery_sessions
    ALTER COLUMN state_schema_version SET DEFAULT 3;
```

- [ ] **Step 3: Re-run SQL string test；opt-in Postgres if available**

```bash
uv run python -m unittest tests.test_platform_messages -v
# optional:
TEST_PLATFORM_POSTGRES=1 uv run python -m unittest tests.test_platform_postgres -v
```

Expected: migration file checks PASS；Postgres suite green when enabled（必要時在 postgres 測試加 assert 新表／default 3／jsonb events 空）。

- [ ] **Step 4: Commit**

```bash
git add migrations/009_question_events_and_schema_version.sql tests/test_platform_messages.py tests/test_platform_postgres.py
git commit -m "$(cat <<'EOF'
feat: migrate question_events to table and schema version 3

EOF
)"
```

---

### Task 4: Wire Platform restore／commit

**Files:**
- Modify: `src/discovery/platform_web.py`（`restore_state`、`load_session`、explore commit 區塊約 L65–74 與 L652–682）
- Modify: `tests/test_platform_messages.py`、`tests/test_platform_pool_locks.py`（fake db／CAS 路徑涵蓋 insert_question_events；fixtures `state_schema_version: 3`）
- Modify: 其他硬編碼 `state_schema_version: 2` 的測試（`test_graph_cache.py`、`test_checkpointing.py` 等）改為 `3` 或 `STATE_SCHEMA_VERSION`

**Interfaces:**
- Consumes: Task 2 helpers + Task 3 table
- Produces:
  - `restore_state(row, message_rows=(), question_event_rows=())` clears residual jsonb messages **and** question_events then hydrates both
  - `load_session` fetches both message and question_event rows
  - explore commit: after messages insert, `insert_question_events(..., start_sequence=len(before_events))` for `new_question_events(before_events, after_events)`

- [ ] **Step 1: Failing platform unit test**

Extend fake-db explore／load test so that when after_session has a new `QuestionEvent`, the commit path executes an INSERT into `discovery_question_events` (assert SQL text or recorded calls). Also assert `session_state_for_persist` payload has empty `question_events`. Prefer extending `tests/test_platform_messages.py` patterns.

Run focused test — expect FAIL before wiring.

- [ ] **Step 2: Wire `platform_web.py`**

```python
def restore_state(row, message_rows=(), question_event_rows=()):
    require_state_schema(row)
    session = SESSION.validate_python(row["state"]) if row["state"] is not None else Session()
    session = replace(
        session,
        snapshot=replace(session.snapshot, messages=(), question_events=()),
    )
    return hydrate_session(session, message_rows, question_event_rows)


def load_session(db, row):
    return restore_state(
        row,
        fetch_message_rows(db, row["id"]),
        fetch_question_event_rows(db, row["id"]),
    )
```

In explore commit (same transaction as messages):

```python
before_events = before.question_events  # from snapshot before explore
# ... after_session = graph.export_session(...)
after_events = after_session.snapshot.question_events
# after successful CAS:
insert_messages(...)
insert_question_events(
    db,
    session_id,
    new_question_events(before_events, after_events),
    start_sequence=len(before_events),
)
```

Import the new helpers next to existing persistence imports.

- [ ] **Step 3: Fix fixture schema versions to 3**

Replace hard-coded `state_schema_version: 2` with `STATE_SCHEMA_VERSION` or `3` in affected tests so `require_state_schema` passes.

- [ ] **Step 4: Run focused + full suite**

```bash
uv run python -m unittest tests.test_session_persistence tests.test_platform_messages tests.test_platform_pool_locks -v
uv run python -m unittest discover -s tests
```

Expected: PASS（允許既有 skipped）。

- [ ] **Step 5: Commit**

```bash
git add src/discovery/platform_web.py tests/test_platform_messages.py tests/test_platform_pool_locks.py tests/test_graph_cache.py tests/test_checkpointing.py
git commit -m "$(cat <<'EOF'
feat: hydrate and append question_events on platform explore

EOF
)"
```

---

### Task 5: Final verification + design checklist

**Files:**
- Modify: `docs/superpowers/specs/2026-12-11-question-events-table-design.md`（§9 完成檢查改 `[x]`；狀態改「設計已核准，實作完成」）

**Interfaces:**
- Consumes: Tasks 1–4
- Produces: verified branch ready for human PR decision

- [ ] **Step 1: Scope／schema grep**

```bash
rg -n "STATE_SCHEMA_VERSION = 3" src/discovery/session_persistence.py
rg -n "discovery_question_events" migrations/009_question_events_and_schema_version.sql src/discovery
rg -n "insert_question_events|fetch_question_event_rows|new_question_events" src/discovery
# items table must not appear
rg -n "discovery_requirement_items|CREATE TABLE.*items" migrations/ || true
```

Expected: schema 3 + events helpers present；no items table migration.

- [ ] **Step 2: Full unittest**

```bash
uv run python -m unittest discover -s tests
```

Expected: OK（skipped allowed）。

- [ ] **Step 3: Mark design checklist**

In the design spec: status → `設計已核准，實作完成`；§9 all `[x]`.

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-12-11-question-events-table-design.md
git commit -m "$(cat <<'EOF'
docs: mark question_events table split complete

EOF
)"
```

---

## Spec coverage（self-review）

| Spec 項 | Task |
|---|---|
| §1 表／瘦 state／schema 3／不做 items | Task 2–4 + Global Constraints |
| §3 表欄位／PK／sequence 0-based | Task 3 |
| §4 helpers／platform wiring | Task 2、4 |
| §5 migration 009 | Task 3 |
| §6 文件 | Task 1 |
| §7 驗證 | Task 2–5 |
| §9 完成檢查 | Task 5 |

無 TBD placeholder；`STATE_SCHEMA_VERSION = 3` 與 `start_sequence=len(before_events)` 在各 task 一致。
