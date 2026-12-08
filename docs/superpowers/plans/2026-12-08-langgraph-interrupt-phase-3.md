# LangGraph Phase 3 Interrupt Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace hand-rolled public-lookup offer and draft confirmation with LangGraph `interrupt`／`Command(resume=…)` while keeping existing client actions and a confirm fallback when the checkpoint is gone.

**Architecture:** One turn = one run; `thread_id = session_id`. `lookup_gate` interrupts before plan／compose when review needs public lookup; `confirm_gate` interrupts after `commit_turn` → `render_response` when status is `awaiting_confirmation`. Gate nodes only call `interrupt` and return. Web／platform map `lookup`／`skip_lookup`／`confirm` to resume; session JSON still exposes a **derived** `lookup_offer`. Business tables stay authoritative; migration **007** drops the DB column.

**Tech Stack:** Python 3.11, unittest, LangGraph ≥1.2,<2 (`langgraph.types.interrupt`, `Command`), existing InMemorySaver／PostgresSaver, stdlib pilot／platform HTTP.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-08-langgraph-interrupt-phase-3-design.md`
- **No** streaming, **no** HTTP server swap, **no** moving pause／stop into interrupt
- Client actions stay `lookup`／`skip_lookup`／`confirm`／`message`／`pause`／`resume`; JSON still has `lookup_offer` (derived)
- Graphs that include either gate **must** compile with a checkpointer; factories default to `InMemorySaver()` when `checkpointer is None`
- Tests: **unittest** via `uv run python -m unittest …`
- Branch: `feat/langgraph-interrupt-phase-3` from current `main`
- Commit after each task; push／PR only when the human asks
- Double-resume rejection is **adapter-enforced** (LangGraph may no-op); pending interrupt on new `message` is abandoned by clearing the thread checkpoint before the new invoke when a pending gate exists

## File map

| File | Responsibility |
|---|---|
| `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/DESIGN_DECISIONS.md`, `docs/DEVELOPMENT.md` | Allow turn-local interrupt; document derived offer／resume／fallback |
| `src/discovery/graph.py` | Gates, wiring, `turn` interrupt／resume handling, docstring |
| `src/discovery/nodes.py` | Optional tiny helpers only if needed; keep gates side-effect free in `graph.py` or thin node fns |
| `src/discovery/web.py` | Derived `lookup_offer`; map actions to resume; abandon pending on new message |
| `src/discovery/platform_web.py` | Same semantics; stop reading／writing DB `lookup_offer` |
| `src/discovery/llm.py` | Default checkpointer; prompt text no longer implies durable `offered` mid-plan |
| `src/discovery/checkpointing.py` | Helpers: pending interrupt inspection, discard thread for abandon |
| `migrations/007_drop_lookup_offer.sql` | Drop column |
| `tests/test_interrupt_gates.py` | New: gate／resume／double-resume／abandon／confirm fallback |
| `tests/test_public_lookup.py` | Update for pre-plan interrupt (skip no longer leaves status `offered`) |
| `tests/test_graph_checkpoint.py`, `tests/test_web.py`, `tests/test_*` | Drop `lookup_offer` column expectations; keep contracts green |

---

### Task 1: Documentation unlock for interrupt

**Files:**
- Modify: `docs/ROADMAP.md`
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/DESIGN_DECISIONS.md`
- Modify: `docs/DEVELOPMENT.md`
- Modify: `src/discovery/graph.py` (module docstring only)

**Interfaces:**
- Produces: docs that allow turn-local `interrupt`／resume; still forbid long-running *run* and streaming／server swap in this batch

- [ ] **Step 1: Edit authoritative docs**

`graph.py` module docstring become:

```python
"""Compile B and B+R per-turn graphs (one run per turn; optional checkpointer; turn-local interrupt gates)."""
```

In `ROADMAP.md`, replace “interrupt/resume gate 仍留待之後” (all FR-008／persistence bullets that still say that) with: stage 3 lands turn-local lookup／confirm interrupt; streaming／server swap remain later.

In `ARCHITECTURE.md`, state: turn-local `interrupt` is allowed for lookup／confirm; session is many runs; business tables remain authoritative.

In `DESIGN_DECISIONS.md`, add or adjust a DD row: turn-local interrupt ≠ long-running session run; checkpoint is execution-only.

In `DEVELOPMENT.md` (near checkpoint／ops notes), add: derived `lookup_offer`; `lookup`／`skip_lookup`／`confirm` resume pending gates; confirm falls back to `DiscoveryGraph.confirm` if checkpoint missing; mention `tests.test_interrupt_gates`.

- [ ] **Step 2: Grep stale “interrupt later” in edited spots**

Run: `rg -n "interrupt/resume gate 仍留待|仍留待之後" docs/ROADMAP.md docs/ARCHITECTURE.md docs/DESIGN_DECISIONS.md docs/DEVELOPMENT.md`

Expected: no hits in those files (other historical docs may still mention older plans).

- [ ] **Step 3: Commit**

```bash
git add docs/ROADMAP.md docs/ARCHITECTURE.md docs/DESIGN_DECISIONS.md docs/DEVELOPMENT.md src/discovery/graph.py
git commit -m "$(cat <<'EOF'
docs: allow turn-local LangGraph interrupt gates

EOF
)"
```

---

### Task 2: Pending-gate helpers + default checkpointer

**Files:**
- Modify: `src/discovery/checkpointing.py`
- Modify: `src/discovery/llm.py`
- Create: `tests/test_interrupt_gates.py`

**Interfaces:**
- Produces:
  - `pending_interrupts(graph, thread_id: str) -> tuple` — interrupt values from `graph.get_state({"configurable": {"thread_id": thread_id}})`
  - `abandon_pending_thread(checkpointer, thread_id: str) -> None` — `checkpointer.delete_thread(thread_id)` when supported
  - `build_model_br`／`build_model_b`／`build_web_graph`: if `checkpointer is None`, use `InMemorySaver()`

- [ ] **Step 1: Failing tests for helpers／default saver**

```python
# tests/test_interrupt_gates.py
import unittest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from typing_extensions import TypedDict

from discovery.checkpointing import abandon_pending_thread, pending_interrupts
from discovery.llm import build_model_br


class _S(TypedDict, total=False):
    n: int


class InterruptHelperTests(unittest.TestCase):
    def test_pending_interrupts_and_abandon(self):
        def gate(state: _S):
            interrupt({"kind": "lookup", "offer": "abc"})
            return {"n": 1}

        builder = StateGraph(_S)
        builder.add_node("gate", gate)
        builder.add_edge(START, "gate")
        builder.add_edge("gate", END)
        saver = InMemorySaver()
        graph = builder.compile(checkpointer=saver)
        cfg_thread = "helper-thread"
        graph.invoke({"n": 0}, {"configurable": {"thread_id": cfg_thread}})
        pending = pending_interrupts(graph, cfg_thread)
        self.assertEqual(pending[0].value["kind"], "lookup")
        abandon_pending_thread(saver, cfg_thread)
        self.assertEqual(pending_interrupts(graph, cfg_thread), ())

    def test_build_model_br_defaults_to_checkpointer(self):
        graph = build_model_br(lambda prompt, raw: '{"operations":[]}', lookup=lambda: ())
        self.assertIsNotNone(graph._checkpointer)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: RED**

Run: `uv run python -m unittest tests.test_interrupt_gates -v`  
Expected: FAIL (helpers missing and／or checkpointer still None)

- [ ] **Step 3: Implement helpers + default saver**

In `checkpointing.py`:

```python
def pending_interrupts(graph, thread_id: str):
    state = graph.get_state({"configurable": {"thread_id": str(thread_id)}})
    values = []
    for task in state.tasks or ():
        values.extend(task.interrupts or ())
    return tuple(values)


def abandon_pending_thread(checkpointer, thread_id: str) -> None:
    if checkpointer is None:
        return
    delete = getattr(checkpointer, "delete_thread", None)
    if delete is not None:
        delete(str(thread_id))
```

In `llm.py` `build_model_b`／`build_model_br`／`build_web_graph`: when `checkpointer is None`, `checkpointer = InMemorySaver()` (import from `langgraph.checkpoint.memory`).

- [ ] **Step 4: GREEN + commit**

Run: `uv run python -m unittest tests.test_interrupt_gates -v`  
Expected: OK

```bash
git add src/discovery/checkpointing.py src/discovery/llm.py tests/test_interrupt_gates.py
git commit -m "$(cat <<'EOF'
feat: add interrupt helpers and default InMemorySaver

EOF
)"
```

---

### Task 3: `lookup_gate` in the B+R graph

**Files:**
- Modify: `src/discovery/graph.py`
- Modify: `tests/test_interrupt_gates.py`
- Modify: `tests/test_graph_checkpoint.py` (node name assertions)
- Modify: `tests/test_public_lookup.py` (behavior under pre-plan interrupt)

**Interfaces:**
- Consumes: checkpointer required; `pending_interrupts`
- Produces:
  - Node `lookup_gate` calling `interrupt({"kind": "lookup", "offer": <turn_id>})` then returning `{}`
  - Removed: `offer_public_lookup`
  - After resume value `{"decision": "approve"|"skip", ...}`: approve → `lookup_public_information` then verdict routes; skip → verdict routes without lookup
  - `DiscoveryGraph.turn`: if invoke result has `__interrupt__`, do **not** require `committed_outcome` for return; expose interrupted outcome／session fields so web can derive offer (see Step 3 for exact return shape)
  - Resume API on `DiscoveryGraph`: e.g. `resume_interrupt(session_id, value: dict) -> TurnOutcome` using `Command(resume=value)`

**Behavioral change (intentional):** lookup approval happens **before** plan／compose (spec §3). A message that needs lookup interrupts; planner runs only after approve／skip. `skip` no longer leaves `public_lookup_status == "offered"`.

- [ ] **Step 1: Failing graph-level tests**

Append to `tests/test_interrupt_gates.py`:

```python
import json
from unittest.mock import Mock

from discovery.llm import build_model_br
from discovery.web import PilotSession
import io


class LookupGateTests(unittest.TestCase):
    def test_message_interrupts_before_lookup_and_approve_runs_provider(self):
        planner_contexts = []

        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                return json.dumps({
                    "verdict": "continue",
                    "rationale": "Need docs.",
                    "findings": [{
                        "description": "Public docs may change options.",
                        "owner": "rd",
                        "user_actionable": False,
                        "decision_impact": "Provider options.",
                        "evidence_ids": [context["current_message"]["id"]],
                        "item_ids": [],
                        "suggested_mode": None,
                        "public_lookup": True,
                    }],
                })
            if "Follow the review" in prompt:
                planner_contexts.append(context)
                return '{"mode":"ask","reply":"After lookup.","question":"Q?","target":null}'
            return '{"operations":[]}'

        lookup = Mock(return_value=())
        graph = build_model_br(model, lookup=lookup)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "Need public coverage?"})
        self.assertIsNotNone(view["lookup_offer"])
        lookup.assert_not_called()
        self.assertEqual(planner_contexts, [])
        session.apply({"action": "lookup", "lookup_offer": view["lookup_offer"]})
        lookup.assert_called_once_with()
        self.assertTrue(planner_contexts)

    def test_skip_lookup_does_not_call_provider(self):
        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                return json.dumps({
                    "verdict": "continue",
                    "rationale": "Need docs.",
                    "findings": [{
                        "description": "Public docs may change options.",
                        "owner": "rd",
                        "user_actionable": False,
                        "decision_impact": "Provider options.",
                        "evidence_ids": [context["current_message"]["id"]],
                        "item_ids": [],
                        "suggested_mode": None,
                        "public_lookup": True,
                    }],
                })
            if "Follow the review" in prompt:
                return '{"mode":"ask","reply":"Skipped lookup.","question":"Q?","target":null}'
            return '{"operations":[]}'

        lookup = Mock()
        graph = build_model_br(model, lookup=lookup)
        session = PilotSession(graph, io.StringIO())
        offer = session.apply({"action": "message", "text": "Need public coverage?"})["lookup_offer"]
        session.apply({"action": "skip_lookup", "lookup_offer": offer})
        lookup.assert_not_called()
```

Update `tests/test_public_lookup.py`:
- Keep approve path assertions (`results`, provider called once).
- Change decline test: after skip, `lookup` not called; **do not** assert `public_lookup_status == "offered"` — assert planner／reply path proceeded without provider (e.g. status not offered, or response present).
- Ensure double lookup after consume still raises 邀請已失效.

Update `tests/test_graph_checkpoint.py`: parent graph contains `lookup_gate`, not `offer_public_lookup`.

- [ ] **Step 2: RED**

Run: `uv run python -m unittest tests.test_interrupt_gates tests.test_public_lookup tests.test_graph_checkpoint -v`  
Expected: FAIL on missing gate／old offer node／skip semantics

- [ ] **Step 3: Implement gate + turn／resume**

In `graph.py`:

```python
from langgraph.types import Command, interrupt
```

Add:

```python
def lookup_gate(state: DiscoveryGraphState) -> DiscoveryGraphState:
    offer = state["turn_id"]
    decision = interrupt({"kind": "lookup", "offer": offer})
    if not isinstance(decision, dict):
        decision = {}
    return {
        "public_lookup_approved": decision.get("decision") == "approve",
        "public_lookup_status": None,
    }
```

Wire `after_review` to return `"lookup_gate"` instead of `"offer_public_lookup"`.  
Edges: `lookup_gate` → conditional: if `public_lookup_approved` then `lookup_public_information` else verdict routes; `lookup_public_information` → verdict routes.  
Delete `offer_public_lookup` node.

Change `DiscoveryGraph.turn`／add `resume_interrupt`:

- Remove the old `lookup_turn_id` + `public_lookup_status == "offered"` continuation path (or keep temporarily unused — prefer delete once web stops calling it).
- After `invoke`, if `state.get("__interrupt__")`: build a `TurnOutcome`／partial view from current session snapshot + interrupt metadata (at minimum leave session consistent; web derives offer from `pending_interrupts`).
- `resume_interrupt(self, session_id, value: dict) -> TurnOutcome`: `self.graph.invoke(Command(resume=value), config)` with same thread_id config.

Exact `TurnOutcome` construction for interrupted turns: prefer returning the latest committed outcome if `commit_turn` already ran; for lookup gate (pre-commit) return an outcome whose snapshot is the pre-turn session snapshot and `public_lookup_status` is unset, while web sets `lookup_offer` from pending interrupt value `offer`.

- [ ] **Step 4: Adapt `PilotSession.apply` for lookup／skip resume**

In `web.py`:

```python
from discovery.checkpointing import pending_interrupts

def derived_lookup_offer(graph, session_id):
    for item in pending_interrupts(graph.graph, session_id):
        value = item.value
        if isinstance(value, dict) and value.get("kind") == "lookup":
            return value.get("offer")
    return None
```

- On `message` completion／interrupt: `self.lookup_offer = derived_lookup_offer(self.graph, self.id)`
- On `lookup`／`skip_lookup`: validate offer; call `graph.resume_interrupt(self.id, {"decision": "approve"|"skip", "offer": offer})`; clear／refresh derived offer
- `skip_lookup` **must** resume (no longer a no-op clear)

- [ ] **Step 5: GREEN + commit**

Run: `uv run python -m unittest tests.test_interrupt_gates tests.test_public_lookup tests.test_graph_checkpoint -v`  
Expected: OK

```bash
git add src/discovery/graph.py src/discovery/web.py tests/test_interrupt_gates.py tests/test_public_lookup.py tests/test_graph_checkpoint.py
git commit -m "$(cat <<'EOF'
feat: interrupt public lookup before planning

EOF
)"
```

---

### Task 4: `confirm_gate` + resume + confirm fallback

**Files:**
- Modify: `src/discovery/graph.py`
- Modify: `src/discovery/web.py`
- Modify: `tests/test_interrupt_gates.py`
- Modify: `tests/test_web.py` / `tests/test_model_discovery.py` as needed

**Interfaces:**
- Produces:
  - After `render_response`, conditional edge to `confirm_gate` when `committed_outcome.snapshot.status == "awaiting_confirmation"` (read from state fields already set by `commit_turn`／`render_response`), else `END`
  - `confirm_gate`: `interrupt({"kind": "confirm", "recommendation": asdict(recommendation)})` then mark completion via subsequent node **or** return updates that set completed — prefer: gate only interrupts; following node `apply_confirmation` sets completed snapshot through existing session mutation patterns used by `DiscoveryGraph.confirm`
  - Web `confirm`: if pending confirm interrupt → `resume_interrupt`; else → `graph.confirm(...)` fallback

- [ ] **Step 1: Failing tests**

```python
class ConfirmGateTests(unittest.TestCase):
    def test_confirm_resume_completes_and_second_resume_rejected(self):
        def model(prompt, raw):
            if "Independently evaluate" in prompt:
                return json.dumps({
                    "verdict": "converged",
                    "rationale": "Done.",
                    "findings": [],
                })
            if "Follow the review" in prompt:
                return '{"mode":"summarize","reply":"Ready."}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=None)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "We agree on daily counts."})
        self.assertEqual(view["status"], "awaiting_confirmation")
        self.assertIsNotNone(view["recommendation"])
        done = session.apply({
            "action": "confirm",
            "recommendation": view["recommendation"],
        })
        self.assertEqual(done["status"], "completed")
        with self.assertRaisesRegex(ValueError, "失效|更新|拒絕|無法"):
            session.apply({
                "action": "confirm",
                "recommendation": view["recommendation"],
            })

    def test_confirm_fallback_without_pending_interrupt(self):
        # Force DB/session awaiting_confirmation with recommendation, no pending interrupt:
        # abandon thread after interrupt OR call graph.confirm path directly after clearing checkpoint.
        def model(prompt, raw):
            if "Independently evaluate" in prompt:
                return json.dumps({"verdict": "converged", "rationale": "Done.", "findings": []})
            if "Follow the review" in prompt:
                return '{"mode":"summarize","reply":"Ready."}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=None)
        session = PilotSession(graph, io.StringIO())
        view = session.apply({"action": "message", "text": "We agree on daily counts."})
        abandon_pending_thread(graph._checkpointer, session.id)
        done = session.apply({
            "action": "confirm",
            "recommendation": view["recommendation"],
        })
        self.assertEqual(done["status"], "completed")
```

- [ ] **Step 2: RED**

Run: `uv run python -m unittest tests.InterruptGateTests tests.test_interrupt_gates.ConfirmGateTests -v`  
(adjust class path to match file)  
Expected: FAIL

- [ ] **Step 3: Implement confirm gate + web confirm**

```python
def confirm_gate(state: DiscoveryGraphState) -> DiscoveryGraphState:
    outcome = state["committed_outcome"]
    recommendation = outcome.snapshot.recommendation
    payload = {
        "kind": "confirm",
        "recommendation": {
            "turn_id": recommendation.turn_id,
            "revision": recommendation.revision,
        },
    }
    decision = interrupt(payload)
    return {"confirm_decision": decision}
```

After resume, node `apply_confirm_decision` validates recommendation match and updates `sessions` like `DiscoveryGraph.confirm` (status completed).  
Wire: `render_response` → conditional → `confirm_gate`｜`END`; `confirm_gate` → `apply_confirm_decision` → `END`.

Web `confirm`:
1. If pending confirm interrupt for session: resume with recommendation payload; reject if none pending on second call
2. Else: `self.graph.confirm(self.id, recommendation)` fallback

Adapter double-resume: before resume, `pending_interrupts` must be non-empty and kind must match; else raise `UserInputError`／`ValueError` with existing Chinese copy style.

- [ ] **Step 4: GREEN + commit**

Run: `uv run python -m unittest tests.test_interrupt_gates tests.test_web tests.test_model_discovery -v`  
Expected: OK

```bash
git add src/discovery/graph.py src/discovery/web.py tests/test_interrupt_gates.py tests/test_web.py tests/test_model_discovery.py
git commit -m "$(cat <<'EOF'
feat: interrupt draft confirmation after render

EOF
)"
```

---

### Task 5: Abandon pending interrupt on new message

**Files:**
- Modify: `src/discovery/web.py`
- Modify: `src/discovery/graph.py` (if abandon belongs in `turn`)
- Modify: `tests/test_interrupt_gates.py`

**Interfaces:**
- Produces: before a new `message` invoke, if `pending_interrupts` non-empty, `abandon_pending_thread(checkpointer, session_id)` then invoke; old `lookup_offer`／confirm invitation becomes invalid

- [ ] **Step 1: Failing test**

```python
class AbandonPendingTests(unittest.TestCase):
    def test_new_message_abandons_lookup_offer(self):
        def model(prompt, raw):
            context = json.loads(raw)
            if "Independently evaluate" in prompt:
                return json.dumps({
                    "verdict": "continue",
                    "rationale": "Need docs.",
                    "findings": [{
                        "description": "Public docs may change options.",
                        "owner": "rd",
                        "user_actionable": False,
                        "decision_impact": "Provider options.",
                        "evidence_ids": [context["current_message"]["id"]],
                        "item_ids": [],
                        "suggested_mode": None,
                        "public_lookup": True,
                    }],
                })
            if "Follow the review" in prompt:
                return '{"mode":"ask","reply":"Next.","question":"Q?","target":null}'
            return '{"operations":[]}'

        graph = build_model_br(model, lookup=Mock(return_value=()))
        session = PilotSession(graph, io.StringIO())
        offer = session.apply({"action": "message", "text": "first"})["lookup_offer"]
        self.assertIsNotNone(offer)
        session.apply({"action": "message", "text": "changed my mind"})
        with self.assertRaisesRegex(ValueError, "邀請已失效"):
            session.apply({"action": "lookup", "lookup_offer": offer})
```

- [ ] **Step 2: RED** then implement abandon in `PilotSession.apply` message branch (and `DiscoveryGraph.turn` if platform calls turn directly)

- [ ] **Step 3: GREEN + commit**

```bash
git commit -m "$(cat <<'EOF'
fix: abandon pending interrupt when a new message arrives

EOF
)"
```

---

### Task 6: Migration 007 + platform cleanup

**Files:**
- Create: `migrations/007_drop_lookup_offer.sql`
- Modify: `src/discovery/platform_web.py`
- Modify: `tests/test_checkpointing.py`, `tests/test_platform_pool_locks.py`, `tests/test_graph_cache.py` (and any SQL／row dicts still setting `lookup_offer`)

**Interfaces:**
- Produces: column dropped; platform no longer SELECTs／SETs `lookup_offer`; pilot／platform both use derived offer only

- [ ] **Step 1: Migration file**

```sql
ALTER TABLE discovery_sessions DROP COLUMN IF EXISTS lookup_offer;
```

- [ ] **Step 2: Remove platform read／write**

Delete `pilot.lookup_offer = row["lookup_offer"]…` and remove `lookup_offer = %s` from the session UPDATE. After load, set `pilot.lookup_offer = derived_lookup_offer(...)` when serving views if needed.

- [ ] **Step 3: Fix unit fixtures** that pass `lookup_offer` into fake rows — remove the key.

- [ ] **Step 4: Run tests**

`uv run python -m unittest tests.test_interrupt_gates tests.test_graph_cache tests.test_platform_pool_locks tests.test_checkpointing -v`  
Expected: OK

Optional: `TEST_PLATFORM_POSTGRES=1` with disposable Postgres (same env as thin verify) for `tests.test_platform_postgres`.

- [ ] **Step 5: Commit**

```bash
git add migrations/007_drop_lookup_offer.sql src/discovery/platform_web.py tests
git commit -m "$(cat <<'EOF'
chore: drop discovery_sessions.lookup_offer

EOF
)"
```

---

### Task 7: Prompt／copy cleanup + full verification

**Files:**
- Modify: `src/discovery/llm.py` (remove “If status is offered, the user has not approved…” implying mid-turn offered-after-plan)
- Modify: `docs/DEVELOPMENT.md` if Task 1 left gaps after implementation details settled

- [ ] **Step 1: Adjust lookup planner instruction** so it describes interrupt／UI approval without claiming `public_lookup_status == offered` mid-plan.

- [ ] **Step 2: Full unittest**

```bash
uv run python -m unittest discover -s tests -q
uv run --group dev ruff check src tests
```

Expected: OK / All checks passed

- [ ] **Step 3: Spec acceptance checklist** in `docs/superpowers/specs/2026-12-08-langgraph-interrupt-phase-3-design.md` — mark items done in the PR description (do not require editing the spec file).

- [ ] **Step 4: Commit if prompt／docs changed**

```bash
git commit -m "$(cat <<'EOF'
docs: align lookup prompts with interrupt gates

EOF
)"
```

- [ ] **Step 5: Stop for human push／PR** (`finishing-a-development-branch`)

---

## Spec coverage

| Spec item | Task |
|---|---|
| Docs allow turn-local interrupt | 1, 7 |
| Default checkpointer／pending helpers | 2 |
| `lookup_gate` before plan; remove `offer_public_lookup` | 3 |
| Derived `lookup_offer`; client actions → resume | 3, 4, 6 |
| `confirm_gate` after render; recommendation bind | 4 |
| Confirm fallback `graph.confirm` | 4 |
| New message abandons pending | 5 |
| Double resume rejected (adapter) | 4 |
| Migration 007 drop column | 6 |
| No streaming／server swap／pause-as-interrupt | Global Constraints |

## Placeholder scan

No TBD. Resume return typing for interrupted pre-commit lookup turns is specified as: keep prior snapshot + derive offer from pending interrupt in web. Confirm completion goes through `apply_confirm_decision` mirroring `DiscoveryGraph.confirm`.
