# LangGraph Phase 4 FastAPI Streaming Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace stdlib HTTP servers with FastAPI/uvicorn for Pilot and Platform, add same-path SSE for streamable actions (progress + plan tokens + done view), and cancel runs on disconnect or `turn_deadline`.

**Architecture:** Thin FastAPI adapter over existing `PilotSession` / platform `perform`. Streamable actions (`message`, `lookup`, `skip_lookup`, resume `confirm`, and platform explore equivalents) return `text/event-stream` with events `progress` / `token` / `done` / `error`. Non-streamable actions keep JSON. Graph uses `stream_mode=["updates","custom"]`; only `plan_and_reply` natural-language deltas become `token` events. Business tables and interrupt/CAS semantics stay unchanged.

**Tech Stack:** Python 3.11, unittest, FastAPI, uvicorn, httpx (via Starlette TestClient), LangGraph ≥1.2,<2, existing frontend JS.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-09-langgraph-streaming-phase-4-design.md`
- **No** WebSocket; **no** long-lived `/api/action/stream` dual endpoint
- **No** changes to interrupt / confirm-fallback / CAS semantics
- SSE events exactly: `progress` `{"stage"}`, `token` `{"text"}`, `done` (view-shaped JSON), `error` `{"error"}`
- Only `done` view is authoritative for `render`; tokens are provisional
- Cancel on ASGI disconnect **and** `turn_deadline`
- Health: mount `GET /healthz` on the **same** Platform FastAPI app; Dockerfile HEALTHCHECK hits `PLATFORM_PORT` `/healthz` (drop separate health process)
- Tests: **unittest** + FastAPI `TestClient`; `uv run python -m unittest …`
- Branch: `feat/langgraph-streaming-phase-4` from updated `main`
- Commit per task; push/PR only when the human asks

## File map

| File | Responsibility |
|---|---|
| `docs/ARCHITECTURE.md`, `ROADMAP.md`, `DEVELOPMENT.md`, `DESIGN_DECISIONS.md` | Allow FastAPI + SSE streaming |
| `pyproject.toml`, `uv.lock` | `fastapi`, `uvicorn` deps |
| `src/discovery/asgi_security.py` | Shared Origin/CSP/security headers helpers |
| `src/discovery/sse.py` | SSE encode helpers + streamable-action set |
| `src/discovery/web_asgi.py` | Pilot FastAPI `create_pilot_app` |
| `src/discovery/platform_asgi.py` | Platform FastAPI `create_platform_app` |
| `src/discovery/web.py` | Keep `PilotSession`/business; `main()` → uvicorn; retire `PilotServer` after parity |
| `src/discovery/platform_web.py` | Keep `perform`/CAS; `main()` → uvicorn; retire stdlib servers |
| `src/discovery/graph.py` / `nodes.py` / `llm.py` | Stream progress + plan tokens |
| `frontend/app.js` (and platform JS if any) | Parse SSE for streamable actions |
| `Dockerfile`, `compose.yaml`, `compose.pilot.yaml` | uvicorn CMD / healthcheck |
| `tests/test_asgi_pilot.py`, `tests/test_asgi_platform.py`, `tests/test_sse.py` | ASGI/SSE/cancel tests |
| `tests/test_web.py` | Retarget to ASGI TestClient |

---

### Task 1: Docs unlock + FastAPI/uvicorn dependencies

**Files:**
- Modify: `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/DEVELOPMENT.md`, `docs/DESIGN_DECISIONS.md`
- Modify: `pyproject.toml`, `uv.lock`

**Interfaces:**
- Produces: docs allow FastAPI + SSE; deps `fastapi>=0.115,<1` and `uvicorn[standard]>=0.32,<1` (adjust only if lock resolution requires a nearby floor; keep `<1`)

- [ ] **Step 1: Edit docs**

In `ARCHITECTURE.md`: remove “streaming / HTTP server swap stay out of this batch”; state FastAPI serves Pilot/Platform; SSE carries progress/token; only `done` view is committed UI state.

In `ROADMAP.md`: mark phase 4 streaming/server swap as this batch.

In `DEVELOPMENT.md`: document `uv run uvicorn discovery.web_asgi:app` / module `main` still works; SSE event table; cancel/deadline.

In `DESIGN_DECISIONS.md`: add DD row — SSE transport ≠ business commit; authoritative view is `done` / JSON response.

- [ ] **Step 2: Add deps and lock**

```toml
# pyproject.toml dependencies append:
    "fastapi>=0.115,<1",
    "uvicorn[standard]>=0.32,<1",
```

```bash
uv lock
uv sync --locked --group dev
```

- [ ] **Step 3: Commit**

```bash
git add docs/ARCHITECTURE.md docs/ROADMAP.md docs/DEVELOPMENT.md docs/DESIGN_DECISIONS.md pyproject.toml uv.lock
git commit -m "$(cat <<'EOF'
docs: unlock FastAPI streaming and add ASGI dependencies

EOF
)"
```

---

### Task 2: SSE helpers + streamable action set

**Files:**
- Create: `src/discovery/sse.py`
- Create: `tests/test_sse.py`

**Interfaces:**
- Produces:
  - `STREAMABLE_ACTIONS = frozenset({"message", "lookup", "skip_lookup", "confirm"})`
  - `format_sse(event: str, data: dict) -> bytes` — `event: …\ndata: <json>\n\n`
  - `is_streamable_action(action: str) -> bool`

- [ ] **Step 1: Failing tests**

```python
# tests/test_sse.py
import json
import unittest

from discovery.sse import STREAMABLE_ACTIONS, format_sse, is_streamable_action


class SseHelperTests(unittest.TestCase):
    def test_streamable_actions(self):
        self.assertTrue(is_streamable_action("message"))
        self.assertTrue(is_streamable_action("confirm"))
        self.assertFalse(is_streamable_action("pause"))
        self.assertEqual(
            STREAMABLE_ACTIONS,
            frozenset({"message", "lookup", "skip_lookup", "confirm"}),
        )

    def test_format_sse_round_trip_shape(self):
        raw = format_sse("progress", {"stage": "review"}).decode()
        self.assertIn("event: progress\n", raw)
        self.assertIn('data: {"stage": "review"}', raw.replace(" ", ""))
        # tolerate compact or spaced JSON — parse the data line
        data_line = next(line for line in raw.splitlines() if line.startswith("data: "))
        self.assertEqual(json.loads(data_line.removeprefix("data: ")), {"stage": "review"})
        self.assertTrue(raw.endswith("\n\n"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: RED** — `uv run python -m unittest tests.test_sse -v`

- [ ] **Step 3: Implement `sse.py`**

```python
import json

STREAMABLE_ACTIONS = frozenset({"message", "lookup", "skip_lookup", "confirm"})


def is_streamable_action(action: str) -> bool:
    return action in STREAMABLE_ACTIONS


def format_sse(event: str, data: dict) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n".encode()
```

- [ ] **Step 4: GREEN + commit**

```bash
git add src/discovery/sse.py tests/test_sse.py
git commit -m "$(cat <<'EOF'
feat: add SSE formatting helpers for streamable actions

EOF
)"
```

---

### Task 3: Pilot FastAPI app with JSON parity

**Files:**
- Create: `src/discovery/web_asgi.py`
- Create: `src/discovery/asgi_security.py` (shared headers / Origin check)
- Modify: `src/discovery/web.py` — extract/reuse `PilotSession` server state object usable by ASGI; `main()` may still use stdlib until Task 8
- Create: `tests/test_asgi_pilot.py`
- Modify: start migrating `tests/test_web.py` HTTP cases to TestClient when easy

**Interfaces:**
- Produces:
  - `create_pilot_app(*, model, trace_dir, origin, access_code, lookup, strategy) -> FastAPI`
  - Routes: `GET /`, `/app.js`, `/style.css`, `/rd`, `/rd.js`; `GET/POST /api/session`; `POST /api/action` (JSON for **all** actions in this task — SSE later); `POST /api/rd`
  - Same cookie `pilot_session`, Origin, CSP behavior as today
  - Module-level `app` factory for uvicorn optional; `discovery.web:main` unchanged this task

- [ ] **Step 1: Failing ASGI test**

```python
# tests/test_asgi_pilot.py
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from discovery.web_asgi import create_pilot_app


class PilotAsgiTests(unittest.TestCase):
    def test_session_and_pause_still_json(self):
        class Model:
            def complete(self, prompt, raw):
                return '{"operations":[],"mode":"ask","reply":"Hi","question":"Q?","target":null}'

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="b",
            )
            client = TestClient(app)
            started = client.post("/api/session", json={"strategy": "b"})
            self.assertEqual(started.status_code, 200)
            paused = client.post("/api/action", json={"action": "pause"})
            self.assertEqual(paused.status_code, 200)
            self.assertEqual(paused.headers["content-type"].split(";")[0], "application/json")
            self.assertIn(paused.json()["status"], ("paused", "exploring", "completed", "awaiting_confirmation"))


if __name__ == "__main__":
    unittest.main()
```

(Adjust session start payload to match real pilot session API.)

- [ ] **Step 2: RED**

- [ ] **Step 3: Implement `create_pilot_app` wrapping existing session logic**

Prefer moving “server state” (sessions dict, locks, model, origin) into a small plain class shared by old `PilotServer` and ASGI so behavior stays one place. Do **not** implement SSE yet — every `/api/action` returns JSON view.

Shared security helper example:

```python
# asgi_security.py
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
}
```

- [ ] **Step 4: GREEN + commit**

```bash
git commit -m "$(cat <<'EOF'
feat: serve pilot over FastAPI with JSON parity

EOF
)"
```

---

### Task 4: Platform FastAPI + compose/Dockerfile health on same app

**Files:**
- Create: `src/discovery/platform_asgi.py`
- Modify: `src/discovery/platform_web.py` — share `perform` / server state; keep stdlib main until Task 8
- Create: `tests/test_asgi_platform.py`
- Modify: `Dockerfile` HEALTHCHECK → `PLATFORM_PORT` `/healthz`
- Modify: `compose.yaml` / `compose.pilot.yaml` only if needed for later uvicorn (CMD can wait until Task 8); prefer updating CMD now to `uvicorn discovery.platform_asgi:app --host 0.0.0.0 --port 8766` **once** `main` exposes app — if not ready, defer CMD to Task 8 but land `/healthz` on app now

**Interfaces:**
- Produces: `create_platform_app(...) -> FastAPI` with `GET /healthz` → `{"ok": true}` (or existing health body); platform JSON routes parity for login/session/explore non-stream path

- [ ] **Step 1: Failing test for `/healthz` and one authenticated JSON path (mock DB as existing tests do)**

- [ ] **Step 2: Implement + GREEN**

- [ ] **Step 3: Update Dockerfile HEALTHCHECK**

```dockerfile
HEALTHCHECK --interval=30s --timeout=6s --start-period=10s CMD ["/app/.venv/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.getenv('PLATFORM_PORT', '8766'), timeout=5)"]
```

- [ ] **Step 4: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: serve platform over FastAPI with shared healthz

EOF
)"
```

---

### Task 5: Graph progress streaming (updates/custom → progress events)

**Files:**
- Modify: `src/discovery/graph.py` — add `stream_turn` / adapter that yields `("progress", {"stage": name})` then final outcome
- Modify: `src/discovery/nodes.py` — optional `get_stream_writer` progress pings at review/plan boundaries (minimal)
- Create/extend: `tests/test_graph_stream.py` or `tests/test_interrupt_gates.py`

**Interfaces:**
- Produces: `DiscoveryGraph.stream_turn(...)` → iterator of `("progress"|"token"|"done", payload)` where this task only guarantees progress+done (token may be absent)
- Consumes: existing checkpointer / interrupt behavior; interrupt must still end with a done-capable view (offer/recommendation)

- [ ] **Step 1: Failing test** — stream a B or B+R turn with mock model; expect at least one progress and a terminal done outcome object / view fields

- [ ] **Step 2: Implement using `graph.stream` / `astream` with `stream_mode=["updates","custom"]`**

Map node names in updates to stage labels (`review`, `plan`, `commit`, …). Run sync graph in `asyncio.to_thread` when called from async routes (document in code comment).

- [ ] **Step 3: GREEN + commit**

```bash
git commit -m "$(cat <<'EOF'
feat: stream graph stage progress events

EOF
)"
```

---

### Task 6: Wire SSE on streamable actions + frontend parser

**Files:**
- Modify: `src/discovery/web_asgi.py`, `src/discovery/platform_asgi.py` — if `is_streamable_action`, return `StreamingResponse` with `media_type="text/event-stream"`
- Modify: `frontend/app.js` — for streamable actions parse SSE; on `done` call `render(view)`; show light progress; ignore tokens until Task 7 or accept empty
- Modify: `tests/test_asgi_pilot.py` — assert SSE content-type and parse `done`

**Interfaces:**
- Produces: SSE sequence ending in `done` with view-shaped JSON; `pause` still JSON
- Interrupt path: first message that hits lookup/confirm gate still ends stream with `done` view containing `lookup_offer` / `recommendation`

- [ ] **Step 1: Failing tests for SSE content-type and `done` event**

```python
def test_message_returns_sse_done_view(self):
    # ... create app with mock model ...
    with client.stream("POST", "/api/action", json={"action": "message", "text": "hello"}) as response:
        self.assertIn("text/event-stream", response.headers["content-type"])
        body = b"".join(response.iter_bytes()).decode()
    self.assertIn("event: done", body)
```

- [ ] **Step 2: Implement StreamingResponse generator calling `stream_turn` + `format_sse`**

- [ ] **Step 3: Frontend**

Keep non-streamable on JSON `request()`. For streamable:

```javascript
// pseudocode — match existing act()/request() style
async function requestStream(path, body) {
  const response = await fetch(path, { method: "POST", headers: {...}, body: JSON.stringify(body) });
  if (!response.headers.get("content-type")?.includes("text/event-stream")) {
    return response.json();
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let view = null;
  // parse event/data lines; on done set view; on error throw
  return view;
}
```

- [ ] **Step 4: GREEN + commit**

```bash
git commit -m "$(cat <<'EOF'
feat: expose SSE for streamable pilot and platform actions

EOF
)"
```

---

### Task 7: Plan-reply token streaming

**Files:**
- Modify: `src/discovery/llm.py` / model caller used by `plan_and_reply` — support streaming completion callback/iterator
- Modify: `src/discovery/nodes.py` `plan_and_reply` — emit token deltas via stream writer; still assemble full JSON/action for state
- Modify: `tests/test_graph_stream.py` / ASGI tests — expect `event: token` when plan returns streamed text
- Modify: `frontend/app.js` — optionally append token text until `done` overwrites

**Interfaces:**
- Produces: `token` events only for natural-language reply portion; no token spam for extract/review JSON

- [ ] **Step 1: Failing test with fake streaming model**

- [ ] **Step 2: Minimal stream seam on ChatCompletions (or test double)** — if production HTTP stream is large, add a callable hook `on_delta(text)` used by node; mock in tests

- [ ] **Step 3: GREEN + commit**

```bash
git commit -m "$(cat <<'EOF'
feat: stream plan_and_reply natural-language tokens

EOF
)"
```

---

### Task 8: Cancel on disconnect + turn_deadline; switch mains to uvicorn; remove stdlib servers

**Files:**
- Modify: ASGI stream generators — watch `request.is_disconnected` / cancellation; cancel work
- Modify: `src/discovery/web.py` `main()` → `uvicorn.run("discovery.web_asgi:app", …)` or build app then run
- Modify: `src/discovery/platform_web.py` `main()` similarly; remove `platform_health_server` separate process
- Modify: `Dockerfile`, `compose.pilot.yaml` CMD to uvicorn if not already
- Delete/stop using `PilotServer` / `PlatformServer` ThreadingHTTPServer classes once unused
- Modify: `tests/test_web.py` fully on TestClient
- Add cancel test (mock long turn; disconnect TestClient stream; assert cancel flag)

**Interfaces:**
- Produces: disconnect cancels; timeout surfaces as `error` SSE or JSON error; `python -m discovery.web` / `platform_web` listen via uvicorn

- [ ] **Step 1: Failing cancel test**

- [ ] **Step 2: Implement cancellation + uvicorn mains + compose/Dockerfile**

Example pilot CMD:

```yaml
command:
  - /app/.venv/bin/uvicorn
  - discovery.web_asgi:app
  - --host
  - 0.0.0.0
  - --port
  - '${PILOT_PORT:-8765}'
```

(Ensure app factory reads env like current `main`.)

- [ ] **Step 3: Full suite**

```bash
uv run --group dev ruff check src tests
uv run python -m unittest discover -s tests -q
```

Expected: OK

- [ ] **Step 4: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: cancel streamed turns on disconnect and run via uvicorn

EOF
)"
```

- [ ] **Step 5: Stop for human push/PR** (`finishing-a-development-branch`)

---

## Spec coverage

| Spec item | Task |
|---|---|
| Docs allow FastAPI/SSE | 1 |
| Deps fastapi/uvicorn | 1 |
| SSE helpers / event names | 2 |
| Pilot FastAPI JSON | 3 |
| Platform FastAPI + healthz same app | 4 |
| progress via updates/custom | 5 |
| Same-path SSE + frontend | 6 |
| plan token stream | 7 |
| Cancel disconnect/deadline; uvicorn CMD; remove stdlib | 8 |
| No WebSocket / no dual stream URL | Global Constraints |

## Placeholder scan

No TBD. Health locked to same Platform app `/healthz`. Token streaming uses an explicit model delta hook so tests do not require a live HTTP SSE provider.
