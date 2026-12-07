# LangGraph Phase 0–2 Checkpoint Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Land LangGraph stages 0–2 with PostgresSaver, compile-once graphs, `reset_turn`, attempt-safe subgraph, connection pool, and shortened explore locks — without interrupt.

**Architecture:** One turn = one graph run; `thread_id = session_id`. Business tables remain authoritative; checkpoint is execution state only. Implement strictly 0 → 1 → 2 with separate commits. Explore no longer holds `FOR UPDATE` across LLM calls; writes use `state_version` CAS.

**Tech Stack:** Python 3.11, unittest, LangGraph ≥1.2,<2, `langgraph-checkpoint-postgres` <2, `psycopg[binary,pool]`, existing stdlib platform server.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-07-langgraph-checkpoint-phase-0-2-design.md`
- **No interrupt**, no removal of `lookup_offer`, no HTTP server swap, no streaming
- **`max_attempts=4`** and existing attempt-stage sequences must keep existing tests green
- Business DB authoritative; checkpoint revision lag → discard thread and rebuild from DB
- `route_on_error` uses truthiness (`state.get("error")`), not `"error" in state`
- Tests: **unittest** (`PYTHONPATH=src uv run python -m unittest …` or `uv run` after package install)
- Branch: prefer `feat/langgraph-checkpoint-phase-0-2` from updated `main` (after Batch A merge) or from current tip if A not merged; do not mix unrelated Batch A security commits into this plan’s review range if avoidable
- Commit after each task; push/PR when the human asks

## File map

| File | Responsibility |
|---|---|
| `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/DESIGN_DECISIONS.md`, `docs/DEVELOPMENT.md` | Allow checkpointer; document pool／saver／non-atomic |
| `src/discovery/graph.py` | `reset_turn`, truthiness routes, compile with optional checkpointer, subgraph wiring |
| `src/discovery/state.py` | `ModelAttempt.id`; Annotated `model_attempts` reducer |
| `src/discovery/nodes.py` | `reset_turn` node; ensure attempts get ids; review wrapper helpers if needed |
| `src/discovery/llm.py` | Factories that compile once／accept shared compiled graph |
| `src/discovery/platform_db.py` | Connection pool; migrate hook for checkpoint `setup()` |
| `src/discovery/platform_web.py` | Shared compiled graphs; configurable retrieve; shortened locks; version CAS; thread_id |
| `src/discovery/web.py` | Compile-once for pilot if applicable |
| `src/discovery/checkpointing.py` | Allowlist, stale-thread discard helpers, saver factory |
| `pyproject.toml` / `uv.lock` | `langgraph-checkpoint-postgres`, `psycopg[binary,pool]` |
| `tests/test_graph_checkpoint.py` | InMemorySaver residual error, attempts ≤4 with subgraph, strict msgpack |
| `tests/test_platform_pool_locks.py` | Unit tests for CAS／no long lock around invoke (mocked) |
| `tests/test_platform_postgres.py` | Opt-in: resume thread, stale checkpoint rebuild |

---

### Task 1: Documentation unlock for checkpointer

**Files:**
- Modify: `docs/ARCHITECTURE.md` (§2.1, §3A.2)
- Modify: `docs/ROADMAP.md` (FR-008 / persistence bullets)
- Modify: `docs/DESIGN_DECISIONS.md` (DD-003 / DD-022 or new DD row)
- Modify: `src/discovery/graph.py` (module docstring only)

**Interfaces:**
- Produces: docs that allow execution checkpointer while stating business tables remain authoritative; `graph.py` docstring no longer says “without a checkpointer”

- [ ] **Step 1: Edit docs and docstring**

`graph.py` first line become:

```python
"""Compile B and B+R per-turn graphs (one run per turn; optional checkpointer)."""
```

In `ARCHITECTURE.md` §2.1 replace the sentence forbidding checkpointer with: per-turn invocation; optional LangGraph checkpointer holds **execution** state only; committed domain state lives in application persistence (`discovery_sessions`).

In §3A.2 retitle/clarify “not one long-running **run**” (session may span many runs).

In `ROADMAP.md`: FR-008 — introduce Postgres checkpointer for execution recovery; interrupt/resume gates remain later.

In `DESIGN_DECISIONS.md`: update DD-003 to “repository authoritative; LangGraph checkpoint is execution-only” and DD-022 note one turn = one run.

- [ ] **Step 2: Grep for contradictions**

Run: `rg -n "without a checkpointer|No cross-turn message reducer, LangGraph checkpointer|初期不引入持久化 checkpoint" docs src/discovery/graph.py`

Expected: no stale forbids left in the edited authoritative spots (ROADMAP may still say interrupt is later).

- [ ] **Step 3: Commit**

```bash
git add docs/ARCHITECTURE.md docs/ROADMAP.md docs/DESIGN_DECISIONS.md src/discovery/graph.py
git commit -m "$(cat <<'EOF'
docs: allow LangGraph execution checkpointer

Clarify one-run-per-turn and that business tables remain authoritative.
EOF
)"
```

---

### Task 2: `reset_turn` + truthiness error routing

**Files:**
- Modify: `src/discovery/nodes.py` — add `reset_turn`
- Modify: `src/discovery/graph.py` — wire `START → reset_turn → load_context` (or `reset_turn` immediately after `load_context` if load must run first; **prefer** `START → load_context → reset_turn` so base/previous load then clear turn-scoped keys that checkpointers might replay)
- Modify: `src/discovery/graph.py` — `route_on_error`
- Create: `tests/test_graph_checkpoint.py`

**Interfaces:**
- Produces:
  - `nodes.reset_turn(state) -> dict` clearing turn-scoped keys to `None` / absent-equivalent
  - `route_on_error` uses `bool(state.get("error"))`
- Consumes: existing `DiscoveryGraphState` keys

**Recommended edge order:** `START → load_context → reset_turn → (control routing…)`. `reset_turn` must clear: `error`, `review`, `preview`, `action`, `action_warning`, `raw_patch`, `committed_outcome`, `response`, `transient_failure`, `review_before_plan_failure`, `public_sources` (turn-scoped), and reset `model_attempts` to `[]` for the new run input (invoke already passes `[]`, but clearing protects checkpointer merges).

- [ ] **Step 1: Failing test — residual error must not force fallback**

```python
# tests/test_graph_checkpoint.py
import unittest
from langgraph.checkpoint.memory import InMemorySaver

from discovery.graph import build_br
from discovery.state import Review


class GraphCheckpointTests(unittest.TestCase):
    def test_prior_error_does_not_force_fallback_next_turn(self):
        calls = {"extract": 0}

        def extract(state):
            calls["extract"] += 1
            if calls["extract"] == 1:
                raise ValueError("boom")
            return {"operations": []}

        def review(state):
            return Review(verdict="continue", summary="ok", findings=())

        def plan(state):
            return type("A", (), {"mode": "defer", "reply": "ok", "question": None})()

        # Use real Action if required by nodes — mirror tests/test_graph.py helpers.
        saver = InMemorySaver()
        graph = build_br(extract=extract, review=review, plan=plan, checkpointer=saver)
        # First turn fails into fallback; second must still call extract successfully.
        graph.turn("s1", "first")
        outcome = graph.turn("s1", "second")
        self.assertIsNone(outcome.error)
        self.assertGreaterEqual(calls["extract"], 2)


if __name__ == "__main__":
    unittest.main()
```

Adapt `plan`／`Action` construction to match `tests/test_graph.py` exactly (copy helper patterns from that file). Extend `build_br`／`DiscoveryGraph` to accept optional `checkpointer=` and pass it to `compile(checkpointer=...)`. Until `reset_turn`+truthiness exist, with InMemorySaver the second turn may hit fallback without calling extract — that is the RED.

- [ ] **Step 2: Run RED**

`uv run python -m unittest tests.test_graph_checkpoint -v`

Expected: FAIL (second turn still errored / extract not called twice).

- [ ] **Step 3: Implement `reset_turn` + routing + optional checkpointer compile**

```python
# nodes.py
def reset_turn(state):
    return {
        "error": None,
        "review": None,
        "preview": None,
        "action": None,
        "action_warning": None,
        "raw_patch": None,
        "committed_outcome": None,
        "response": None,
        "transient_failure": None,
        "review_before_plan_failure": None,
        "public_sources": None,
        "public_lookup_status": None,
        "scoped_knowledge": None,
        "model_attempts": [],
    }
```

```python
# graph.py route_on_error
lambda state: bool(state.get("error")),
{True: "fallback", False: success},
```

Wire node; `builder.compile(checkpointer=checkpointer)` when provided. `DiscoveryGraph.__init__` stores compiled graph as today.

- [ ] **Step 4: GREEN + full graph regression**

`uv run python -m unittest tests.test_graph_checkpoint tests.test_graph tests.test_session_control -v`

- [ ] **Step 5: Commit**

```bash
git commit -m "feat: reset turn state and route errors by truthiness"
```

---

### Task 3: Compile once + configurable retrieve

**Files:**
- Modify: `src/discovery/llm.py` — `build_web_graph` / server-level factory
- Modify: `src/discovery/platform_web.py` — cache compiled graphs on `PlatformServer`; explore passes retrieve via config
- Modify: `src/discovery/web.py` — same for pilot if it rebuilds per request
- Modify: `src/discovery/graph.py` / `nodes.py` — retrieve node reads from `config` / `RunnableConfig`

**Interfaces:**
- Produces: `PlatformServer` holds `self.graphs: dict[str, DiscoveryGraph]` built once in `__init__`／`main`
- Retrieve signature stays `Callable[[str], dict]`; node uses `config["configurable"]["retrieve"]` when present, else constructor-injected retrieve for CLI

- [ ] **Step 1: Failing test**

Add unittest that monkeypatches `build_web_graph` to count calls while handling two `view`/`explore` actions on one `PlatformServer` (pattern from `tests/test_platform_model_crypto.py` / login lifecycle mocks). Expect exactly one build per strategy for the server lifetime.

Alternatively lighter: unit-test a new `get_or_build_graph(cache, strategy, …)` helper:

```python
def test_get_or_build_graph_caches_by_strategy(self):
    builds = []
    def factory(strategy):
        builds.append(strategy)
        return object()
    cache = {}
    a = get_or_build_graph(cache, "b", factory)
    b = get_or_build_graph(cache, "b", factory)
    self.assertIs(a, b)
    self.assertEqual(builds, ["b"])
```

- [ ] **Step 2: RED then implement cache helper + wire platform**

```python
# e.g. in llm.py
def get_or_build_graph(cache, strategy, factory):
    if strategy not in cache:
        cache[strategy] = factory(strategy)
    return cache[strategy]
```

Change retrieve node to:

```python
from langchain_core.runnables import RunnableConfig

def retrieve_knowledge(state, config: RunnableConfig):
    retrieve = config.get("configurable", {}).get("retrieve")
    if retrieve is None:
        return {}
    message = state.get("user_message")
    return {"scoped_knowledge": retrieve(message.text if message else "")}
```

`DiscoveryGraph.turn` passes `config={"configurable": {"thread_id": session_id, **extra}}` when checkpointer or retrieve extras exist.

Platform `session_action`: stop calling `build_web_graph` per request; use `self.server.graphs[strategy]` and pass `retrieve=lambda text: self.retrieve_knowledge(...)` through turn config.

- [ ] **Step 3: Run tests**

`uv run python -m unittest tests.test_graph tests.test_graph_checkpoint discover -s tests -q` (full suite once before commit)

- [ ] **Step 4: Commit**

```bash
git commit -m "feat: compile discovery graphs once per process"
```

---

### Task 4: `ModelAttempt.id` + merge reducer

**Files:**
- Modify: `src/discovery/state.py`
- Modify: `src/discovery/nodes.py` / `llm.py` wherever `ModelAttempt(...)` is constructed — always set `id`
- Create/extend: `tests/test_graph_checkpoint.py`

**Interfaces:**
- Produces:
  - `ModelAttempt` with `id: str` (default `field(default_factory=lambda: uuid4().hex)`)
  - `merge_model_attempts(left, right) -> list[ModelAttempt]`
  - `DiscoveryGraphState["model_attempts"]` as `Annotated[list[ModelAttempt], merge_model_attempts]`

```python
def merge_model_attempts(left, right):
    left = left or []
    right = right or []
    seen = {attempt.id for attempt in left}
    merged = list(left)
    for attempt in right:
        if attempt.id not in seen:
            merged.append(attempt)
            seen.add(attempt.id)
    return merged
```

- [ ] **Step 1: Failing test — duplicate ids collapsed; distinct kept**

```python
def test_merge_model_attempts_dedupes_by_id(self):
    from discovery.state import ModelAttempt, merge_model_attempts
    a = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
    b = ModelAttempt(id="1", stage="extract", elapsed_seconds=0.1)
    c = ModelAttempt(id="2", stage="review", elapsed_seconds=0.2)
    self.assertEqual([x.id for x in merge_model_attempts([a], [b, c])], ["1", "2"])
```

- [ ] **Step 2: Implement + ensure all constructors populate id**

- [ ] **Step 3: Run `tests.test_model_discovery tests.test_graph tests.test_graph_checkpoint`**

- [ ] **Step 4: Commit**

```bash
git commit -m "feat: dedupe model_attempts with id-aware reducer"
```

---

### Task 5: Extract `review_graph` subgraph

**Files:**
- Modify: `src/discovery/graph.py` — build nested graph for review→repair→route prep
- Modify: tests as needed if node names in traces change (prefer wrapper so external attempt stages unchanged)

**Interfaces:**
- Produces: `build_review_graph(...)` returning compiled subgraph or node functions; parent adds wrapper node `run_review_graph` that invokes subgraph and returns only `{review, model_attempts, preview, error, ...}` increments
- **Constraint:** existing `test_model_discovery` stage lists must remain valid

- [ ] **Step 1: Characterize current edges**

Document in the commit message the moved nodes: `review_discovery`, `repair_recording_gaps`, and routing currently in `after_review`／`after_repair` **except** `offer_public_lookup`／`lookup_public_information` which stay on parent (interrupt comes later; keep hand-rolled lookup on parent).

- [ ] **Step 2: Failing test if subgraph double-counts attempts**

With InMemorySaver + forced repair path, assert `len(outcome.model_attempts) <= 4` and no duplicated ids.

- [ ] **Step 3: Implement subgraph + wrapper**

Use private channel names inside subgraph if required; wrapper maps back. Do **not** share a bare `operator.add` on `model_attempts` across parent/child.

- [ ] **Step 4: Full discovery regression**

`uv run python -m unittest tests.test_model_discovery tests.test_graph tests.test_recording_repair tests.test_public_lookup -v`

- [ ] **Step 5: Commit**

```bash
git commit -m "refactor: extract review_graph subgraph with attempt-safe wrapper"
```

---

### Task 6: Connection pool + shortened explore locks

**Files:**
- Modify: `pyproject.toml` — ensure `psycopg[binary,pool]` (adjust existing `psycopg[binary]` extra)
- Modify: `src/discovery/platform_db.py` — `get_pool()`, `connect()` uses pool connection; `close_pool()` for tests
- Modify: `src/discovery/platform_web.py` — explore／handoff／rd_submit locking
- Create: `tests/test_platform_pool_locks.py`
- Possibly: `migrations/007_session_write_version.sql` only if CAS needs a new column — **prefer existing `state_version`** already on `discovery_sessions`

**Interfaces:**
- Produces:
  - `pool_connection()` context manager yielding dict_row connection
  - Explore flow: `SELECT …` **without** long `FOR UPDATE` spanning `pilot.apply`; writeback:

```sql
UPDATE discovery_sessions
SET state = %s, state_version = %s, lookup_offer = %s, updated_at = now()
WHERE id = %s AND state_version = %s
```

If `rowcount == 0` → 409 busy.

Keep short `FOR UPDATE NOWAIT` only around the final write if still desired, **or** pure CAS without row lock.

- [ ] **Step 1: Failing unit test for CAS**

Mock db execute rowcount 0 → `session_action`／helper returns 409.

- [ ] **Step 2: Implement pool + CAS write path; remove LLM-spanning lock**

`perform` currently locks on SELECT for explore — change to unlocked read; apply graph; CAS update.

- [ ] **Step 3: Run unit tests + skip postgres if unavailable**

- [ ] **Step 4: Commit**

```bash
git commit -m "feat: pool DB connections and CAS session writes"
```

---

### Task 7: PostgresSaver + migrate setup + stale rebuild + allowlist

**Files:**
- Create: `src/discovery/checkpointing.py`
- Modify: `src/discovery/platform_db.py` `migrate()` — after SQL migrations, run `PostgresSaver.setup()`
- Modify: `src/discovery/graph.py` / `platform_web.py` / `main` — compile with saver when env/DSN available
- Modify: `pyproject.toml` + `uv.lock` — `langgraph-checkpoint-postgres>=2.0.0,<3` or whatever matches langgraph 1.2 (pin `<2` per spec if package major is 1.x; **resolve actual PyPI major at implement time** and keep compatible with `langgraph>=1.2,<2`)
- Extend: `tests/test_graph_checkpoint.py` (InMemory stale simulation); `tests/test_platform_postgres.py` when env set
- Modify: `docs/DEVELOPMENT.md`

**Interfaces:**
- Produces:
  - `CHECKPOINT_ALLOWLIST` / `make_postgres_saver(dsn) -> PostgresSaver`
  - `discard_stale_thread(saver, thread_id, db_revision)` — if checkpoint channel carries `base.revision` (or dedicated `committed_revision` key written each successful commit) `< db_revision`, call `saver.delete_thread(thread_id)`
  - Invoke config always includes `thread_id=str(session_id)`

**Stale marker:** On each successful platform commit, ensure graph state／checkpoint includes committed snapshot revision (already in `base`／outcome). Before invoke, read DB revision; if `graph.get_state(config)` shows older committed revision, `delete_thread` then continue.

- [ ] **Step 1: Add dependency and failing strict-msgpack / stale tests with InMemorySaver**

```python
def test_strict_msgpack_round_trip_model_attempt(self):
    import os
    os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"
    # build graph with InMemorySaver(allowlist=...) if API requires
    ...
```

Implement allowlist per `langgraph-checkpoint` README (`allowed_msgpack_modules` or saver ctor).

- [ ] **Step 2: Wire migrate setup**

```python
def setup_checkpoint_tables():
    from langgraph.checkpoint.postgres import PostgresSaver
    dsn = os.environ["PG…" ]  # build from PG* env like psycopg
    with PostgresSaver.from_conn_string(dsn) as saver:
        saver.setup()
```

Call at end of `migrate()`.

- [ ] **Step 3: Platform compile with saver; delete_thread on session delete if such path exists**

- [ ] **Step 4: Postgres integration assertions** (skipUnless)

- New server instance, same `thread_id`, second turn works
- Force older checkpoint then assert rebuild (delete_thread called / turn succeeds from DB)

- [ ] **Step 5: Commit**

```bash
git commit -m "feat: add PostgresSaver with stale thread rebuild"
```

---

### Task 8: DEVELOPMENT docs + final verification

**Files:**
- Modify: `docs/DEVELOPMENT.md` — pool, `setup()`, prune／delete_thread, non-atomic warning, `LANGGRAPH_STRICT_MSGPACK`
- Optionally tick checkboxes in the design spec (docs-only)

- [ ] **Step 1: Write ops paragraphs**

- [ ] **Step 2: Full suite**

`uv run python -m unittest discover -s tests -q`  
Expected: OK (Postgres skipped unless env set)

- [ ] **Step 3: Commit docs**

```bash
git commit -m "docs: explain checkpoint setup, pooling, and prune"
```

- [ ] **Step 4: Stop for human push／PR** (finishing-a-development-branch)

---

## Spec coverage self-review

| Spec item | Task |
|---|---|
| Doc unlock | 1 |
| `reset_turn` + truthiness | 2 |
| Compile once + configurable | 3 |
| Attempt id + reducer | 4 |
| `review_graph` subgraph | 5 |
| Pool + shortened locks / CAS | 6 |
| PostgresSaver, setup, allowlist, stale rebuild, delete_thread | 7 |
| DEVELOPMENT + verification | 8 |
| No interrupt / no lookup_offer removal | Global Constraints |

## Placeholder scan

No TBD left; package major for `langgraph-checkpoint-postgres` resolved at Task 7 implement time against PyPI + langgraph 1.2.

## Type consistency

- `merge_model_attempts` / `ModelAttempt.id` used in Tasks 4–5
- `checkpointer=` optional on builders from Task 2 onward
- `thread_id` in `configurable` from Tasks 3／7
- CAS uses existing `state_version` column
