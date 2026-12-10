# Messages Table Split (DB-2／DB-3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist discovery conversation messages in `discovery_messages` (append-only), keep a slim `discovery_sessions.state` jsonb without messages, and separate blob schema versioning (`state_schema_version`) from CAS (`state_version`).

**Architecture:** Platform load path hydrates `Session.snapshot.messages` from the messages table; commit path strips messages from the jsonb dump, CAS-updates the session row, and INSERTs only new message rows in the same transaction. Domain `Session`／`Snapshot`／graph APIs stay unchanged. Migration `008` backfills then strips in one shot.

**Tech Stack:** Python 3.11, unittest (`uv run python -m unittest …`), PostgreSQL／psycopg, existing Pydantic `TypeAdapter(Session)`, Docker Compose migrate job.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-10-messages-table-split-design.md`
- **Append-only** message rows; no update／delete of existing messages this batch
- **Hydrate** into existing `Snapshot.messages`; do not change graph public API
- `state_version` = CAS only; `state_schema_version` = blob shape; `STATE_SCHEMA_VERSION = 2`
- Migration is **one-shot** (no dual-read fallback); jsonb must not keep messages after `008`
- Tests: **unittest** via `uv run python -m unittest …` (project default; not pytest)
- Branch: `feat/messages-table-split` (already created from `main` after PR #7)
- Commit after each task; push／PR only when the human asks
- Do **not** split `question_events`／items; do **not** change interrupt／SSE／CAS HTTP 409 meaning
- Pilot in-memory path unchanged (no Postgres messages table there)

## File map

| File | Responsibility |
|---|---|
| `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, `docs/ROADMAP.md`, `docs/DESIGN_DECISIONS.md` | Document messages table authority, hydrate, schema vs CAS |
| `src/discovery/session_persistence.py` | Schema check, strip, row↔Message, new-message diff, INSERT helper |
| `src/discovery/platform_web.py` | `restore_state`／`load_session`／commit path wiring; HTTP error mapping |
| `migrations/008_messages_and_schema_version.sql` | Create table, backfill, strip jsonb messages, set schema=2 |
| `tests/test_session_persistence.py` | Unit tests for helpers (no Postgres) |
| `tests/test_platform_pool_locks.py` | Update `restore_state`／CAS expectations for schema column |
| `tests/test_platform_messages.py` | Fake-db or focused tests for load／append／409 rollback semantics |
| `tests/test_platform_postgres.py` | Opt-in: after migrate, messages live in table; state jsonb has empty messages |

---

### Task 1: Documentation unlock

**Files:**
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/DEVELOPMENT.md`
- Modify: `docs/ROADMAP.md`
- Modify: `docs/DESIGN_DECISIONS.md` (add／adjust one DD row if a short decision log fits existing style)

**Interfaces:**
- Produces: docs that allow messages-table persistence and `state_schema_version`; still forbid question_events split／doc mega-slim in this batch

- [ ] **Step 1: Edit authoritative docs**

In `ARCHITECTURE.md` near platform persistence (§6.1／committed domain state): state that committed conversation messages are stored in `discovery_messages`; `discovery_sessions.state` holds the rest of `Session` without embedding the message list; loads hydrate into `Snapshot.messages`.

In `DEVELOPMENT.md` near platform／CAS notes: document `state_version` (optimistic lock) vs `state_schema_version` (blob shape, current `2`); mention migration `008`; note append-only inserts on explore commit; point to `tests.test_session_persistence`.

In `ROADMAP.md`／persistence bullets that still imply “whole session jsonb including messages”: update to messages-table + slim state.

In `DESIGN_DECISIONS.md`, add a short row: messages table is authoritative for conversation rows; schema version is independent of CAS counter.

- [ ] **Step 2: Grep stale “整包 Session jsonb 含 messages” style claims in edited files**

Run: `rg -n "state jsonb|state_version|messages 表|discovery_messages" docs/ARCHITECTURE.md docs/DEVELOPMENT.md docs/ROADMAP.md docs/DESIGN_DECISIONS.md`

Expected: edited spots describe split + schema／CAS separation (no requirement to purge historical review README).

- [ ] **Step 3: Commit**

```bash
git add docs/ARCHITECTURE.md docs/DEVELOPMENT.md docs/ROADMAP.md docs/DESIGN_DECISIONS.md
git commit -m "$(cat <<'EOF'
docs: allow messages table and state_schema_version

EOF
)"
```

---

### Task 2: Persistence helpers + schema gate (TDD)

**Files:**
- Create: `src/discovery/session_persistence.py`
- Create: `tests/test_session_persistence.py`
- Modify: `src/discovery/platform_web.py` (`restore_state`, constants)

**Interfaces:**
- Produces:
  - `STATE_SCHEMA_VERSION: int = 2`
  - `class UnsupportedStateSchema(ValueError)` with `.code` in `{"too_old","too_new","invalid"}` and Chinese `.user_message`
  - `require_state_schema(row: Mapping) -> None` — reads `state_schema_version`; raises `UnsupportedStateSchema`
  - `messages_from_rows(rows: Iterable[Mapping]) -> tuple[Message, ...]`
  - `hydrate_session(session: Session, rows: Iterable[Mapping]) -> Session` — replace `snapshot.messages` via `dataclasses.replace`
  - `session_state_for_persist(session: Session) -> dict` — `SESSION.dump_python(..., mode="json")` then force `snapshot.messages` to `[]`
  - `new_messages(before: tuple[Message, ...], after: tuple[Message, ...]) -> tuple[Message, ...]` — by `id` set difference, preserve `after` order
  - `restore_state(row, message_rows=())` in `platform_web` — schema check via `require_state_schema`; validate blob; hydrate; **do not** treat CAS `state_version` as schema

- [ ] **Step 1: Write failing unit tests**

Create `tests/test_session_persistence.py`:

```python
"""Unit tests for session message persistence helpers."""

import unittest
from dataclasses import replace

from discovery.session_persistence import (
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    hydrate_session,
    messages_from_rows,
    new_messages,
    require_state_schema,
    session_state_for_persist,
)
from discovery.state import Message, Session, Snapshot


class RequireStateSchemaTests(unittest.TestCase):
    def test_current_schema_ok(self):
        require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION})

    def test_too_old(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": 1})
        self.assertEqual(ctx.exception.code, "too_old")
        self.assertIn("升級", ctx.exception.user_message)

    def test_too_new(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": STATE_SCHEMA_VERSION + 1})
        self.assertEqual(ctx.exception.code, "too_new")

    def test_invalid_type(self):
        with self.assertRaises(UnsupportedStateSchema) as ctx:
            require_state_schema({"state_schema_version": "2"})
        self.assertEqual(ctx.exception.code, "invalid")


class MessageRoundTripTests(unittest.TestCase):
    def test_messages_from_rows_orders_by_sequence(self):
        rows = [
            {
                "id": "b", "role": "assistant", "text": "hi", "turn_id": "t1",
                "sequence": 2, "is_control": False, "public_sources": [],
            },
            {
                "id": "a", "role": "user", "text": "yo", "turn_id": "t1",
                "sequence": 1, "is_control": False,
                "public_sources": [{"title": "T", "url": "https://e.invalid", "excerpt": "x"}],
            },
        ]
        messages = messages_from_rows(rows)
        self.assertEqual([m.id for m in messages], ["a", "b"])
        self.assertEqual(messages[0].public_sources[0].title, "T")

    def test_hydrate_replaces_snapshot_messages(self):
        session = Session(snapshot=Snapshot(messages=(Message("x", "user", "old"),)))
        rows = [{
            "id": "n", "role": "user", "text": "new", "turn_id": "",
            "sequence": 1, "is_control": False, "public_sources": [],
        }]
        out = hydrate_session(session, rows)
        self.assertEqual([m.id for m in out.snapshot.messages], ["n"])

    def test_persist_strips_messages(self):
        session = Session(snapshot=Snapshot(
            messages=(Message("m1", "user", "hello", turn_id="t", sequence=1),),
            revision=3,
        ))
        payload = session_state_for_persist(session)
        self.assertEqual(payload["snapshot"]["messages"], [])
        self.assertEqual(payload["snapshot"]["revision"], 3)

    def test_new_messages_appends_only(self):
        before = (Message("a", "user", "1", sequence=1),)
        after = (
            Message("a", "user", "1", sequence=1),
            Message("b", "assistant", "2", sequence=2),
        )
        self.assertEqual([m.id for m in new_messages(before, after)], ["b"])


if __name__ == "__main__":
    unittest.main()
```

Also add／update in `tests/test_platform_pool_locks.py`:

```python
def test_restore_state_requires_schema_version(self):
    from discovery.platform_web import restore_state
    from discovery.session_persistence import UnsupportedStateSchema
    with self.assertRaises(UnsupportedStateSchema):
        restore_state({"state_version": 2, "state": None})  # missing state_schema_version
```

And change `test_incremented_state_version_still_restores` to pass `state_schema_version: 2`:

```python
def test_incremented_state_version_still_restores(self):
    session = restore_state({"state_version": 2, "state_schema_version": 2, "state": None})
    self.assertEqual(session.snapshot.revision, 0)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run python -m unittest tests.test_session_persistence -v`

Expected: FAIL (ImportError／module missing) or assertion failures before helpers exist.

- [ ] **Step 3: Minimal implementation**

Create `src/discovery/session_persistence.py`:

```python
"""Persist discovery Session blobs and append-only message rows."""

from collections.abc import Iterable, Mapping
from dataclasses import replace

from pydantic import TypeAdapter

from .public_lookup import PublicSource
from .state import Message, Session, Snapshot

STATE_SCHEMA_VERSION = 2
SESSION = TypeAdapter(Session)


class UnsupportedStateSchema(ValueError):
    def __init__(self, code: str, user_message: str):
        self.code = code
        self.user_message = user_message
        super().__init__(user_message)


def require_state_schema(row: Mapping) -> None:
    version = row.get("state_schema_version")
    if type(version) is not int:
        raise UnsupportedStateSchema("invalid", "場次資料版本無效。")
    if version < STATE_SCHEMA_VERSION:
        raise UnsupportedStateSchema("too_old", "場次資料尚未遷移，請執行資料庫升級。")
    if version > STATE_SCHEMA_VERSION:
        raise UnsupportedStateSchema("too_new", "場次資料版本過新，請升級應用程式。")


def messages_from_rows(rows: Iterable[Mapping]) -> tuple[Message, ...]:
    ordered = sorted(rows, key=lambda row: int(row["sequence"]))
    messages = []
    for row in ordered:
        sources = tuple(
            PublicSource(**source) if isinstance(source, Mapping) else source
            for source in (row.get("public_sources") or [])
        )
        messages.append(Message(
            id=row["id"],
            role=row["role"],
            text=row["text"],
            turn_id=row.get("turn_id") or "",
            sequence=int(row["sequence"]),
            is_control=bool(row.get("is_control") or False),
            public_sources=sources,
        ))
    return tuple(messages)


def hydrate_session(session: Session, rows: Iterable[Mapping]) -> Session:
    messages = messages_from_rows(rows)
    return replace(session, snapshot=replace(session.snapshot, messages=messages))


def session_state_for_persist(session: Session) -> dict:
    payload = SESSION.dump_python(session, mode="json")
    snapshot = dict(payload.get("snapshot") or {})
    snapshot["messages"] = []
    payload["snapshot"] = snapshot
    return payload


def new_messages(before: tuple[Message, ...], after: tuple[Message, ...]) -> tuple[Message, ...]:
    seen = {message.id for message in before}
    return tuple(message for message in after if message.id not in seen)
```

Update `platform_web.restore_state`:

```python
from .session_persistence import (
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    hydrate_session,
    require_state_schema,
    session_state_for_persist,
)

def restore_state(row, message_rows=()):
    require_state_schema(row)
    session = SESSION.validate_python(row["state"]) if row["state"] is not None else Session()
    # Ignore any residual jsonb messages; table rows win.
    session = replace(session, snapshot=replace(session.snapshot, messages=()))
    return hydrate_session(session, message_rows)
```

Remove reliance on `SESSION_VERSION` for restore (keep the name only if still referenced elsewhere; otherwise delete the constant).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run python -m unittest tests.test_session_persistence tests.TestPlatformExploreLocks.test_incremented_state_version_still_restores tests.TestPlatformExploreLocks.test_restore_state_requires_schema_version -v`

Expected: PASS (adjust test class names to match file if different).

- [ ] **Step 5: Commit**

```bash
git add src/discovery/session_persistence.py src/discovery/platform_web.py tests/test_session_persistence.py tests/test_platform_pool_locks.py
git commit -m "$(cat <<'EOF'
feat: add session message persistence helpers and schema gate

EOF
)"
```

---

### Task 3: Migration `008` (table + backfill + strip)

**Files:**
- Create: `migrations/008_messages_and_schema_version.sql`
- Modify: `tests/test_platform_postgres.py` (assertions when `TEST_PLATFORM_POSTGRES` set) **or** add a focused migrate smoke that runs only under that env

**Interfaces:**
- Produces: after `migrate()`, every session has `state_schema_version = 2`, `discovery_messages` rows for prior jsonb messages, and `state->snapshot->messages` is `[]`

- [ ] **Step 1: Write failing opt-in assertion (skipUnless postgres)**

In `tests/test_platform_postgres.py` inside `exercise_platform` after first `migrate()`, or as a new method called from it:

```python
def assert_messages_table_ready(self):
    with connect() as db:
        cols = {
            row["column_name"]
            for row in db.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_name = 'discovery_sessions'"""
            )
        }
        self.assertIn("state_schema_version", cols)
        exists = db.execute(
            """SELECT 1 FROM information_schema.tables
               WHERE table_name = 'discovery_messages'"""
        ).fetchone()
        self.assertIsNotNone(exists)
```

Call it right after `migrate()` in `exercise_platform`. Without migration file this fails under postgres CI／local opt-in.

- [ ] **Step 2: Run opt-in test (if postgres available) to see failure**

Run: `TEST_PLATFORM_POSTGRES=1 uv run python -m unittest tests.PlatformPostgresTests.test_role_isolation_and_state_after_server_restart -v`

Expected without `008`: FAIL missing table／column. If postgres unavailable, still add the SQL file in Step 3 and rely on review; do not skip creating migration.

- [ ] **Step 3: Write migration SQL**

Create `migrations/008_messages_and_schema_version.sql`:

```sql
CREATE TABLE discovery_messages (
    session_id uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE,
    id text NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    text text NOT NULL,
    turn_id text NOT NULL DEFAULT '',
    sequence integer NOT NULL,
    is_control boolean NOT NULL DEFAULT false,
    public_sources jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, sequence)
);
CREATE INDEX discovery_messages_session_sequence_idx
    ON discovery_messages (session_id, sequence);

ALTER TABLE discovery_sessions
    ADD COLUMN state_schema_version integer NOT NULL DEFAULT 1;

INSERT INTO discovery_messages (
    session_id, id, role, text, turn_id, sequence, is_control, public_sources
)
SELECT
    s.id,
    msg.elem->>'id',
    msg.elem->>'role',
    COALESCE(msg.elem->>'text', ''),
    COALESCE(msg.elem->>'turn_id', ''),
    COALESCE((msg.elem->>'sequence')::integer, 0),
    COALESCE((msg.elem->>'is_control')::boolean, false),
    COALESCE(msg.elem->'public_sources', '[]'::jsonb)
FROM discovery_sessions AS s
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(s.state->'snapshot'->'messages', '[]'::jsonb)
) AS msg(elem)
WHERE s.state IS NOT NULL
  AND jsonb_typeof(s.state->'snapshot'->'messages') = 'array'
  AND jsonb_array_length(s.state->'snapshot'->'messages') > 0
  AND COALESCE(msg.elem->>'id', '') <> ''
  AND msg.elem->>'role' IN ('user', 'assistant');

UPDATE discovery_sessions
SET state = jsonb_set(state, '{snapshot,messages}', '[]'::jsonb, true)
WHERE state IS NOT NULL
  AND state ? 'snapshot';

UPDATE discovery_sessions SET state_schema_version = 2;
```

Note: `platform_db.migrate()` runs each file via `db.execute(path.read_text())` like prior multi-statement migrations — keep the same style as `001`／`004`.

- [ ] **Step 4: Re-run opt-in postgres test if available**

Expected: PASS migrate smoke; full exercise still green.

- [ ] **Step 5: Commit**

```bash
git add migrations/008_messages_and_schema_version.sql tests/test_platform_postgres.py
git commit -m "$(cat <<'EOF'
feat: migrate messages into discovery_messages with schema v2

EOF
)"
```

---

### Task 4: Platform load／commit wiring

**Files:**
- Modify: `src/discovery/session_persistence.py` (add `fetch_message_rows`, `insert_messages`)
- Modify: `src/discovery/platform_web.py` (`load_session`, explore commit)
- Create: `tests/test_platform_messages.py`

**Interfaces:**
- Consumes: helpers from Task 2; table from Task 3
- Produces:
  - `fetch_message_rows(db, session_id) -> list[dict]`
  - `insert_messages(db, session_id, messages: tuple[Message, ...]) -> None`
  - `load_session(db, row) -> Session` — `restore_state(row, fetch_message_rows(...))`
  - Explore commit uses `session_state_for_persist` + `new_messages` + `insert_messages` + CAS updating `state_schema_version = STATE_SCHEMA_VERSION`

- [ ] **Step 1: Failing tests for load／append／409**

Create `tests/test_platform_messages.py` with a tiny fake db capturing SQL (mirror `tests/test_platform_pool_locks.py` patterns):

```python
"""Platform message load/commit wiring."""

import unittest
from unittest.mock import MagicMock, patch

from discovery.session_persistence import STATE_SCHEMA_VERSION, new_messages, session_state_for_persist
from discovery.state import Message, Session, Snapshot


class FakeResult:
    def __init__(self, rowcount=1, rows=None):
        self.rowcount = rowcount
        self._rows = rows or []

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeDb:
    def __init__(self):
        self.statements = []
        self.params = []
        self.rowcount_for_update = 1

    def execute(self, sql, params=None):
        self.statements.append(sql)
        self.params.append(params)
        if "FROM discovery_messages" in sql:
            return FakeResult(rows=[{
                "id": "m1", "role": "user", "text": "hi", "turn_id": "t",
                "sequence": 1, "is_control": False, "public_sources": [],
            }])
        if sql.strip().startswith("UPDATE discovery_sessions"):
            return FakeResult(rowcount=self.rowcount_for_update)
        return FakeResult()

    def rollback(self):
        self.rolled_back = True


class LoadSessionTests(unittest.TestCase):
    def test_load_session_hydrates_messages(self):
        from discovery.platform_web import load_session
        db = FakeDb()
        row = {"id": "11111111-1111-1111-1111-111111111111",
               "state_version": 1, "state_schema_version": 2, "state": None}
        session = load_session(db, row)
        self.assertEqual(session.snapshot.messages[0].id, "m1")
        self.assertTrue(any("discovery_messages" in s for s in db.statements))


class CommitMessagesTests(unittest.TestCase):
    def test_insert_messages_sql(self):
        from discovery.session_persistence import insert_messages
        db = FakeDb()
        insert_messages(db, "11111111-1111-1111-1111-111111111111", (
            Message("a", "user", "x", turn_id="t", sequence=1),
        ))
        self.assertTrue(any("INSERT INTO discovery_messages" in s for s in db.statements))
```

Extend with a test that explore-style commit helper／patched `session_action` path includes both INSERT and CAS `state_schema_version` when you wire it — keep the first failing slice small if needed, then add:

```python
    def test_cas_update_sets_schema_version(self):
        # After wiring, the UPDATE string must mention state_schema_version
        ...
```

- [ ] **Step 2: Run tests — expect fail**

Run: `uv run python -m unittest tests.test_platform_messages -v`

Expected: FAIL (`load_session`／`insert_messages` missing).

- [ ] **Step 3: Implement helpers + wire platform_web**

Add to `session_persistence.py`:

```python
def fetch_message_rows(db, session_id):
    result = db.execute(
        """SELECT id, role, text, turn_id, sequence, is_control, public_sources
           FROM discovery_messages WHERE session_id = %s ORDER BY sequence""",
        (session_id,),
    )
    return list(result.fetchall())


def insert_messages(db, session_id, messages: tuple[Message, ...]) -> None:
    for message in messages:
        db.execute(
            """INSERT INTO discovery_messages
               (session_id, id, role, text, turn_id, sequence, is_control, public_sources)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                session_id,
                message.id,
                message.role,
                message.text,
                message.turn_id,
                message.sequence,
                message.is_control,
                Jsonb([
                    {"title": s.title, "url": s.url, "excerpt": s.excerpt}
                    for s in message.public_sources
                ]),
            ),
        )
```

(`Jsonb` import from `psycopg.types.json` in this module, or pass already-wrapped values from `platform_web` if you want to keep persistence free of psycopg — prefer Jsonb here to match platform writes.)

In `platform_web.py`:

```python
def load_session(db, row):
    return restore_state(row, fetch_message_rows(db, row["id"]))
```

Replace `restore_state(row)` call sites that have `db` with `load_session(db, row)` (wiki_view path and explore restore).

On explore successful commit, replace dump／update block with:

```python
before_messages = before.messages  # from snapshot taken before apply
after_session = graph.export_session(pilot.id)
after_messages = after_session.snapshot.messages
expected = row["state_version"]
updated = db.execute(
    """UPDATE discovery_sessions
       SET state = %s, state_version = %s, state_schema_version = %s, updated_at = now()
       WHERE id = %s AND state_version = %s""",
    (
        Jsonb(session_state_for_persist(after_session)),
        expected + 1,
        STATE_SCHEMA_VERSION,
        session_id,
        expected,
    ),
)
if getattr(updated, "rowcount", None) == 0:
    db.rollback()
    return 409, {"error": "場次正在處理另一個操作，請稍後再試。"}, {}
insert_messages(db, session_id, new_messages(before_messages, after_messages))
```

**Ordering note:** Prefer INSERT **after** successful CAS in the same transaction (as above) so a lost CAS never inserts; if you INSERT before CAS, you must rollback on conflict (also acceptable — match tests). Spec requires same transaction and no dirty rows on 409.

Also fix any other write of `SESSION.dump_python(...)` for discovery session state to use `session_state_for_persist`.

- [ ] **Step 4: Run unit tests**

Run: `uv run python -m unittest tests.test_platform_messages tests.test_session_persistence tests.test_platform_pool_locks -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/discovery/session_persistence.py src/discovery/platform_web.py tests/test_platform_messages.py
git commit -m "$(cat <<'EOF'
feat: hydrate and append-persist platform discovery messages

EOF
)"
```

---

### Task 5: HTTP error mapping for schema mismatches

**Files:**
- Modify: `src/discovery/platform_web.py` (and `platform_asgi.py` if it mirrors error translation)
- Modify: `tests/test_platform_messages.py` or `tests/test_asgi_platform.py`

**Interfaces:**
- Consumes: `UnsupportedStateSchema`
- Produces: API responses with `UnsupportedStateSchema.user_message` (400), not generic「資料格式有誤」

- [ ] **Step 1: Failing test**

```python
class SchemaErrorMappingTests(unittest.TestCase):
    def test_unsupported_schema_uses_user_message(self):
        from discovery.session_persistence import UnsupportedStateSchema
        # Exercise the same except path session_action／handler uses:
        # e.g. call a small helper map_platform_error(exc) -> (status, body)
        from discovery.platform_web import map_persistence_error
        status, body = map_persistence_error(
            UnsupportedStateSchema("too_new", "場次資料版本過新，請升級應用程式。")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "場次資料版本過新，請升級應用程式。")
```

If you prefer not to add `map_persistence_error`, assert via the existing except branches by factoring one liner — but the plan requires a concrete callable or an integration assert; pick the helper to keep the test hermetic.

- [ ] **Step 2: Run — expect fail**

Run: `uv run python -m unittest tests.SchemaErrorMappingTests -v`

- [ ] **Step 3: Implement mapping and wire except**

```python
def map_persistence_error(error):
    if isinstance(error, UnsupportedStateSchema):
        return 400, {"error": error.user_message}
    raise error
```

In `session_action`／handler paths that currently catch `ValueError` and return「資料格式有誤」, handle `UnsupportedStateSchema` **before** the generic ValueError branch (or use `map_persistence_error`). Mirror in ASGI if it catches the same.

- [ ] **Step 4: Run tests — expect pass**

Run: `uv run python -m unittest tests.test_platform_messages tests.test_asgi_platform -v`

- [ ] **Step 5: Commit**

```bash
git add src/discovery/platform_web.py src/discovery/platform_asgi.py tests/test_platform_messages.py
git commit -m "$(cat <<'EOF'
fix: return clear errors for unsupported state schema versions

EOF
)"
```

---

### Task 6: Regression + docs checklist + final verify

**Files:**
- Modify: docs only if Task 1 left gaps vs §7 of the spec
- Modify: tests only if a regression fails for missing `state_schema_version` in fakes

**Interfaces:**
- Produces: green full unittest suite (sans opt-in postgres if env unset); spec §9 checklist mentally satisfied

- [ ] **Step 1: Fix fake rows in unit tests**

Grep fakes that build discovery session rows:

Run: `rg -n "state_version.: 1|\"state_version\": 1" tests/`

Add `"state_schema_version": 2` wherever `restore_state`／`load_session` is exercised.

- [ ] **Step 2: Full unit regression**

Run: `uv run python -m unittest discover -s tests -v`

Expected: all non-skipped tests PASS.

- [ ] **Step 3: Ruff (project convention)**

Run: `uv run ruff check src tests`

Expected: clean (or fix only issues introduced by this branch).

- [ ] **Step 4: Commit any test／doc fixes**

```bash
git add docs tests src
git commit -m "$(cat <<'EOF'
test: align fakes with state_schema_version and finish messages split

EOF
)"
```

(Skip empty commit if nothing left.)

- [ ] **Step 5: Stop for human review／PR**

Do not push unless asked. Summarize commits and remaining opt-in postgres verification.

---

## Self-review (plan vs spec)

| Spec item | Task |
|---|---|
| `discovery_messages` append-only table | Task 3 SQL + Task 4 INSERT |
| Slim `state` without messages | Task 2 `session_state_for_persist` + Task 3 strip + Task 4 write |
| `state_schema_version` vs CAS `state_version` | Task 2／3／4 |
| One-shot backfill migration `008` | Task 3 |
| Hydrate into `Snapshot.messages` | Task 2／4 `load_session` |
| Clear too_old／too_new errors | Task 2／5 |
| Tests: backfill／hydrate／append／409／schema／regression | Tasks 2–6 |
| Docs | Task 1／6 |
| Out of scope (question_events, dual-read, pilot PG messages) | Global Constraints — no tasks |

No intentional placeholders remain; helper names are consistent across tasks (`require_state_schema`, `session_state_for_persist`, `new_messages`, `load_session`, `insert_messages`, `UnsupportedStateSchema`).
