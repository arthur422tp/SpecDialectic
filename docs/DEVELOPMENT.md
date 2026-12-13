# SpecDialectic development and deployment guide

Run commands from the repository root. For a product overview, see the [project README](../README.md).

P0a includes the conversation-only A baseline and B and B+R discovery
workflows with typed patch validation. See the [design documents](README.md)
for the project scope.

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
```

`uv sync --locked` installs the `specdialectic` package, so imports of `discovery` do not need `PYTHONPATH=src`. The older `PYTHONPATH=src` prefix still works before the package is installed. The terminal entry point is `specdialectic`; workspace administration is `specdialectic-platform-db`.

Run a B+R turn locally and print the compiled graph as Mermaid:

```sh
uv run python - <<'PY'
from discovery.graph import build_br
from discovery.state import Action, Preview, Review

discovery = build_br(
    extract=lambda state: (state["user_message"].text,),
    validate=lambda state: Preview(state["base"].items + state["raw_patch"]),
    review=lambda _: Review("converged", "The remaining investigation belongs to RD."),
    plan=lambda _: Action("RD can check which data sources are available."),
)

result = discovery.turn("demo", "Show daily order volume.")
print(result.response)
print(discovery.confirm("demo", result.snapshot.recommendation).status)
print(discovery.graph.get_graph().draw_mermaid())
PY
```

`build_b` takes a direct `propose` callback and a `validate` callback. `build_br` takes separate extraction, validation, review, and planning callbacks. Use the same instance and session ID for subsequent turns. `export_snapshot` returns the current in-memory draft, including when discussion is paused.

## Session control and typed patches

Both builders recognize clear pause and stop requests before running discovery.
They also accept an optional `control_intent` callback for host-specific
recognition. See the [Session Control Event contract](ARCHITECTURE.md#3a3-session-control-event-interface).

The builders use the M1.2 typed validator by default when `validate` is omitted.
Return an `{"operations": [...]}` envelope from extraction, or supply that
envelope as `Proposal.patch` in B. An empty operations list is valid. Use the
current user message ID and prior committed message IDs as evidence. The
validator records per-operation errors, and the reviewer and planner receive
the validated preview. The conversation router and test doubles can continue
to inject a validator.

## Run with a model endpoint

Copy `.env.template` to `.env` and fill in the full Chat Completions URL and
model identifier for your remote API or local deployment. The endpoint must
support JSON mode. Leave `DISCOVERY_MODEL_API_KEY` empty if authentication
is unnecessary. A bearer key requires HTTPS.

```sh
uv run --env-file .env python - <<'PY'
import os
from discovery.llm import ChatCompletionsModel, build_model_b

model = ChatCompletionsModel(
    os.environ["DISCOVERY_MODEL_ENDPOINT"],
    os.environ["DISCOVERY_MODEL_NAME"],
    api_key=os.getenv("DISCOVERY_MODEL_API_KEY") or None,
    timeout=float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20"),
)
discovery = build_model_b(model)
result = discovery.turn("demo", "I need to see daily order volumes.")
print(result.response)
print(result.snapshot.status, result.model_attempts)
PY
```

Use `build_model_br(model)` to include an independent Reviewer. Both builders also
accept a callable that takes the system instruction and JSON context and
returns one JSON string per provider attempt. The shared budget allows one
retry per turn and at most four total attempts. The HTTP adapter applies a
20-second socket timeout by default. Each outcome records the stage, elapsed
time, and error type for each attempt. After the user explicitly confirms the
draft, pass the latest recommendation to `discovery.confirm`.

## Interactive CLI

```sh
uv run --locked --env-file .env specdialectic
```

The interactive terminal asks for missing model settings and lets you choose Quick discovery or Independent review. Scripted runs can use `--arm b`, `--arm br`, or `--arm a` (conversation-only baseline). Export in A saves the visible conversation as Markdown.

| Command | Action |
| --- | --- |
| `/pause` or `/stop` | Pause exploration and keep the current draft. |
| `/resume` | Reopen exploration and clear any pending recommendation. |
| `/confirm` | Confirm the latest B+R recommendation. |
| `/export [path.md]` | Save the current draft, including paused drafts. The default is `discovery-draft.md`. |
| `/quit` | End the CLI session. |

The CLI creates a local JSONL trace under `discovery-traces/`. Pass
`--trace path.jsonl` to choose a new trace file. The trace includes messages,
committed items, applied operations, rejection reasons, review and chosen
questions, session controls, and provider attempts with latency, available
token counts, and validation reason codes when available. Trace files contain
discussion text. Exported drafts include
the current revision, known decisions and their sources, and unresolved
verification owners. The CLI requires a new path when a trace or export
already exists. Export the draft before quitting if you need a readable
copy. Each CLI invocation starts a new in-memory session.

### Replay a synthetic smoke case

Pipe the same scripted input into each arm. Each invocation writes a separate
trace with its own session ID. The fixture folder also includes a scope
correction and a report with an unresolved data-access check.

```sh
for arm in a b br; do
  uv run --locked --env-file .env specdialectic --arm "$arm" \
    < tests/fixtures/discovery/requester-stop.txt
done
```

These inputs check the wiring and trace format. Use the evaluation protocol
for pilot case selection, adaptive requester simulation, and blind scoring.

### Run the synthetic A/A check

```sh
mkdir -p test-output
uv run --env-file .env python -m discovery.evaluation \
  --manifest tests/fixtures/evaluation/aa-development.json \
  --trace test-output/aa-smoke.jsonl
```

This runs two fresh A sessions per synthetic development case. Each case
specifies the maximum number of adaptive requester replies before a final
summary request. A simulated stop is recorded as an explicit session control
and skips the final summary request. The judge receives the visible transcript and reference
targets. The common brief receives only the transcript. The trace stores the
manifest SHA-256 and seed for the case order. Use a new trace path for each
run. The reported error metrics and paired bootstrap interval are descriptive
for this development set. By default, the configured model serves all roles.

For split-model development checks, add `--split-models`. Set
`EVALUATION_REQUESTER_MODEL_ENDPOINT` and `EVALUATION_REQUESTER_MODEL_NAME`,
and the corresponding variables with `JUDGE` and `NORMALIZER` in place of
`REQUESTER`. Each role accepts its own optional `_MODEL_API_KEY`. The
trace records all four configured model versions and the 8192-token
completion limit. Choose a different model family for Judge and Discovery.
The CLI checks that the configured names differ. The Luna-only USD budget
requires shared-model mode.

Accepting an ordinary recap ends the simulated conversation without formally
completing a draft. A formal confirmation requires the latest application
recommendation.

For an A/B/B+R development comparison, add `--comparison paired` and use a new
trace path. All three arms use the same opening, requester policy, reply cap,
judge and normalizer. The report keeps every assigned run and shows the
residual-count differences for A vs B, B vs B+R and A vs B+R. A positive
difference means the second arm has fewer residual clarifications.

For standard OpenAI `gpt-6-luna`, add `--budget-usd 1` to share a US$1 cap
across all model calls, including retries. This mode caps completions at 8192
tokens and reserves at conservative context and pricing limits before calls.
The trace records each attempted provider call, reported usage, and retained
reservation. If the next request cannot fit, the runner writes a partial
JSON report identifying completed, interrupted and unstarted assignments,
records the blocked request in the trace, and exits with status 2.

### Configure budgets for split-model checks

Pass `--budget-config path.json` with `--split-models`. The JSON contains
`overall_usd` and four objects named `discovery`, `requester`, `judge`,
and `normalizer`. Each role takes `usd` for its run-wide cap,
`request_input_tokens` for the deployed provider's maximum billable input
tokens per call, and `input_usd_per_token` and `output_usd_per_token` for
conservative unit prices. Use the highest applicable rates and verify the
provider respects the bounds before a paid run. The runner requests at most
8192 completion tokens. The CLI reserves the full call cost before sending,
then reconciles when valid usage is available. A USD stop writes a partial
report and exits with status 2.

To compare equal Discovery resources, add a `session` object with
`input_tokens`, `output_tokens`, `attempts`, `seconds`,
`request_input_tokens` and `request_output_tokens`. Use 8192 for
`request_output_tokens` and a request input bound at least as large as the
Discovery role's bound. The allowance resets per assignment and includes
retries. Elapsed Discovery call time is checked before the next request.
An in-flight request can finish after the time allowance. A session resource
stop preserves and scores the committed transcript and continues the remaining
assignments. Scoring and simulation are charged to their respective roles.

## Pilot web interface

The browser HTML, CSS and JavaScript live in the root `frontend/` directory.

```sh
uv run --locked --env-file .env python -m discovery.web
uv run uvicorn discovery.web_asgi:app --host 127.0.0.1 --port 8765
```

`python -m discovery.web` listens through uvicorn. The ASGI app is `discovery.web_asgi:app`. Direct uvicorn reads `PILOT_PORT`, `DISCOVERY_PILOT_ORIGIN`, `DISCOVERY_PILOT_CODE`, `DISCOVERY_TRACE_DIR`, and `DISCOVERY_WEB_STRATEGY`.

Streamable actions (`message`, `lookup`, `skip_lookup`, resume `confirm`, and platform explore equivalents) respond with `text/event-stream`. Other actions stay JSON.

| event | data | meaning |
| --- | --- | --- |
| `progress` | `{"stage": "<name>"}` | provisional stage |
| `token` | `{"text": "<delta>"}` | provisional plan-reply text |
| `done` | view-shaped JSON | authoritative UI state |
| `error` | `{"error": "<message>"}` | displayed error; stream ends |

Client disconnect cancels the in-flight run. `turn_deadline` (`DISCOVERY_TURN_TIMEOUT_SECONDS`, default 60) also cancels the turn and ends the stream with `error`. Only `done` (or a non-stream JSON response) is committed UI state.

Open [the local pilot](http://127.0.0.1:8765). Choose Quick discovery or Independent review before starting a conversation. Set the model in the local browser if it was not configured in the environment. Each browser can
start a discussion, view the committed draft, pause or resume, and download Markdown. A refresh in the same browser restores the
session while the server is running. Download the draft before restarting
the server. JSONL traces are written under `discovery-traces/` with the
discussion text and turn details.

Docker runs in its own network namespace. Use a model URL reachable from
inside the container. On Docker Desktop, use `host.docker.internal` for a
model running on the host. The local Docker pilot publishes only port 8765
on the host loopback address. If port 8765 is already in use, run
`PILOT_PORT=18765 docker compose -f compose.pilot.yaml up --build` and open
`http://127.0.0.1:18765`.

For invited remote participants, place the loopback server behind an HTTPS
reverse proxy. Set `DISCOVERY_PILOT_CODE` to an unguessable access code and
pass `--origin https://your-pilot-host` with the exact public origin. Forward
requests to `127.0.0.1:8765` and preserve the browser's Origin header. Give
participants the URL and access code. The server permits up to 20 in-memory
sessions per process and expires inactive sessions and their RD invites after
24 hours. Previously written JSONL traces remain on disk. The per-turn budget
for upstream requests defaults to 60 seconds (`DISCOVERY_TURN_TIMEOUT_SECONDS`).
Transient upstream failures preserve the message and allow the discussion to
continue.

### Optional public lookup

For the Independent review mode, configure
`DISCOVERY_SEARCH_QUERY` with a public search topic of up to 500 characters.
The two web interfaces load a search adapter when its credentials are available. With an official OpenAI Discovery endpoint, it defaults to the
Responses API using the configured Discovery model and key. Set
`DISCOVERY_SEARCH_MODE` or `DISCOVERY_SEARCH_MODEL` to override those defaults.

| Mode | Search API | Configuration |
| --- | --- | --- |
| `openai-responses` | OpenAI Responses with `web_search` | Set `DISCOVERY_SEARCH_MODEL` to a supported model. Uses `OPENAI_API_KEY` or the existing Discovery key when Discovery also calls official OpenAI. |
| `chat-completions` | Chat Completions with `web_search_options` | Set `DISCOVERY_SEARCH_MODEL` to a search-enabled deployment. For official OpenAI, use `gpt-5-search-api`. |
| `gemini` | Gemini Interactions with `google_search` | Set `DISCOVERY_SEARCH_MODEL` to a supported model and provide `GEMINI_API_KEY`. Set `DISCOVERY_GEMINI_API_REVISION` when the deployment requires a particular revision. |
| `brave` | Brave Web Search | Set `BRAVE_SEARCH_API_KEY`. No search model setting is required. |

`DISCOVERY_SEARCH_API_KEY` can supply a key explicitly in any mode.
`DISCOVERY_SEARCH_ENDPOINT` can select a compatible HTTPS endpoint using the
same request and citation format. A custom endpoint requires its own
`DISCOVERY_SEARCH_API_KEY`. When no mode is selected, a configured legacy
Brave key selects Brave, otherwise the default is OpenAI Responses.

When the Reviewer flags a relevant external question, the browser displays
**上網查詢** and **先不用**. Only approval sends a request. The request
contains the configured public topic. Some hosted search tools may issue
multiple upstream queries within that request. The planner receives up to three cited results. Source material
helps compare options. Account permissions and actual update feasibility
remain subject to RD verification. When the server has no search configuration,
it runs the normal conversation without a search offer.

### RD handoff pilot

Once the browser has recorded draft items, **交給 RD** captures the current
revision and creates an invite URL. Share it only with the intended reviewer.
The invite lets RD view the submitted snapshot and send one reply. RD can use
**用 AI 整理** to draft an editable response from their technical notes. Only
**送出 RD 回覆** publishes it. The requester uses **查看 RD 回覆** and may accept
or return the response. The disposition is tracked separately from their
editable discovery draft. This pilot supports one handoff per in-memory
session. Restarting the server invalidates invites. The local trace includes
submitted RD notes and replies.

## Multi-project platform via Docker Compose

Copy `.env.template` to `.env` and set a unique `POSTGRES_PASSWORD`. Start
the database, migration job and app, then open the dashboard at port 8766.
If no model was supplied via environment variables, run
`docker compose logs app` to find the one-time setup code. Enter it in the
dashboard along with the model settings. The server encrypts that shared
API key with `PLATFORM_SETTINGS_KEY` (a Fernet key) before writing it to
PostgreSQL. Generate one with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
Store that key separately from database dumps: a backup without this key
cannot recover the API key. Restrict access to the database, the key, and
backups.
Environment settings override the saved configuration when provided.

The migration command also runs `PostgresSaver.setup()` after the application
SQL migrations. The platform enables durable LangGraph checkpoints whenever
the standard `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` variables
are present. Checkpoints use the session UUID as
`thread_id`; the application state in `discovery_sessions` remains
authoritative. Session JSON exposes a derived `lookup_offer`. Client actions
`lookup`, `skip_lookup`, and `confirm` resume pending interrupt gates.
`confirm` falls back to `DiscoveryGraph.confirm` if the checkpoint is missing.
Gate behavior is covered by `tests.test_interrupt_gates`. Checkpoint writes and the application transaction are not
atomic. A failed turn leaves the database snapshot as the source of truth.
The application-level invariant is that the same session/thread must never run
concurrently, including across replicas. Keep the in-process per-session
`RLock`; before an Explore graph invocation, PostgreSQL additionally takes a
transaction-scoped advisory try-lock keyed by the session UUID. A replica that
cannot take that lock returns HTTP 409 before any model call or checkpoint
write. Before each graph invocation, a checkpoint whose committed draft
revision is older than the database snapshot—or whose state cannot be
deserialized/read—is deleted and rebuilt from the database state.

The platform hot path borrows connections from a `psycopg_pool.ConnectionPool`
(minimum 0, maximum 16, 5 second wait). One-off CLI commands and the migration
job open short-lived connections. LangGraph uses a separate autocommit pool
with the same size limits so checkpoint I/O does not share the application
transaction. If that pool is exhausted or PostgreSQL is briefly unavailable,
the request returns HTTP 503. Explore does not hold `FOR UPDATE` across the
model call; the write compares `state_version` and returns HTTP 409 when
another turn already committed.

`state_version` is the optimistic-lock counter for explore commits only.
`state_schema_version` records the shape of the `discovery_sessions.state` jsonb
blob (current value `4` after migration `010_items_and_schema_version.sql`).
Do not use `state_version` to infer blob compatibility. Migration `008` creates
`discovery_messages`, backfills prior jsonb messages, strips
`snapshot.messages` from `state`, and sets `state_schema_version = 2`. Migration
`009` creates `discovery_question_events`, backfills prior jsonb question events,
strips `snapshot.question_events` from `state`, and sets `state_schema_version = 3`.
Migration `010` creates `discovery_items`, backfills typed RequirementItem objects,
leaves string notes in `snapshot.items`, and sets `state_schema_version = 4`.
On explore commit, the platform writes a slim state blob, CAS-updates
`state_version` and `state_schema_version`, append-only `INSERT`s only new
message rows and new question_event rows, and replace-set syncs `discovery_items`
in the same transaction. Load and hydrate behavior is covered by
`tests.test_session_persistence`.

Checkpoint deserialization uses an explicit project-type allowlist and is
covered with `LANGGRAPH_STRICT_MSGPACK=true`. `PostgresSaver.setup()` runs only
inside the migration command, after application SQL, so app replicas do not
race to create checkpoint tables. When permanently deleting a
session, call `PostgresSaver.delete_thread(str(session_id))`; operators may use
the same call to prune abandoned checkpoint threads. There is no scheduled
prune job. Do not copy connection
strings or checkpoint payloads into logs.

Start Compose with the first command below. The remaining commands create the workspace and two accounts.

```sh
docker compose up -d --build
docker compose exec app /app/.venv/bin/specdialectic-platform-db create-workspace Demo
docker compose exec app /app/.venv/bin/specdialectic-platform-db add-user requester@example.com --workspace Demo
docker compose exec app /app/.venv/bin/specdialectic-platform-db add-user rd@example.com --workspace Demo
```

The `add-user` command prompts privately for a password and requires an
existing workspace. The first account in a workspace administers its Enterprise
Wiki. To grant an existing account access to another workspace or promote
a member, run the corresponding command.

```sh
docker compose exec app /app/.venv/bin/specdialectic-platform-db add-member rd@example.com --workspace Demo
docker compose exec app /app/.venv/bin/specdialectic-platform-db promote-admin rd@example.com --workspace Demo
```

Account maintenance commands invalidate all active sessions for the affected
account:

```sh
docker compose exec app /app/.venv/bin/specdialectic-platform-db change-password requester@example.com
docker compose exec app /app/.venv/bin/specdialectic-platform-db disable-user requester@example.com
```

`change-password` prompts privately unless `PLATFORM_NEW_PASSWORD` is set.
`disable-user` prevents future logins. An authenticated platform client can
send the `logout_all` action to invalidate every login session for its account,
including the current one.

A workspace member can start a project with
another workspace member. The creator maintains that project's Wiki, and both
project members can start sessions. Each session records its requester and
assigned RD. RD sees the assigned conversation in the project list and can
read the submitted version once the requester hands it off. PostgreSQL holds
login sessions, committed discovery state, submitted snapshots and review
results. Migration 004 marks existing persisted sessions as schema version 1.
Future format changes can migrate or decode them by version. Existing
memory-only pilot sessions are separate.

Open [the platform](http://127.0.0.1:8766). The dashboard lists your projects
and conversations and allows viewing and downloading scoped OKF bundles.
Session Wiki is a read-only projection of saved discovery evidence and review.
The RD view uses the submitted draft. Enterprise and Project Wiki are published
rules maintained by the workspace administrator and project creator respectively.
The platform supplies applicable published rules to Discovery as scoped context.
Compose binds to localhost and retains its PostgreSQL volume across restarts.

### Restart, backup, and restore

`compose.yaml` sets `restart: unless-stopped` on `db` and `app`.
`compose.pilot.yaml` sets the same policy on `pilot`. The `migrate` job
is one-shot and has no restart policy.

`./scripts/backup-postgres.sh` writes a timestamped dump to
`backups/dialectic-YYYYMMDD-HHMMSS.sql.gz`. That directory is gitignored.
Dumps use `pg_dump --clean --if-exists`, so they include `DROP` statements and a restore can replace an existing schema.
Keep `PLATFORM_SETTINGS_KEY` in a separate store from these files. A dump
without the key cannot decrypt the saved API key.

Restore drill: stop the app, restore one dump, then start the app again.
Omit `--yes` and the restore script refuses to run.

```sh
docker compose stop app
./scripts/restore-postgres.sh --yes backups/dialectic-YYYYMMDD-HHMMSS.sql.gz
docker compose start app
```

For a thin Postgres check, with a reachable database:

```sh
TEST_PLATFORM_POSTGRES=1 uv run python -m unittest tests.test_platform_postgres tests.test_checkpointing -v
```

The CI unittest job already sets `TEST_PLATFORM_POSTGRES=1`.

### Platform HTTPS and health

Set `PLATFORM_ORIGIN` to the exact public HTTPS origin, such as
`https://discovery.example.com`, and run the reverse proxy on the Compose
host. Point it at `http://127.0.0.1:8766` and preserve the browser's
`Origin` header. Keep the backend port bound to localhost. The HTTPS origin
enables Secure login cookies. This Caddy example forwards to the local port.

```caddyfile
{
    servers {
        timeouts {
            read_header 5s
            read_body 10s
        }
    }
}

discovery.example.com {
    reverse_proxy 127.0.0.1:8766 {
        header_up X-Real-IP {remote_host}
    }
}
```

Set `PLATFORM_TRUSTED_PROXY` to the exact proxy peer IP as seen by the app
inside the container, which may be the Docker gateway address. The app only
honors `X-Real-IP` from that peer. Configure the proxy to overwrite the
header and ensure untrusted clients cannot reach the backend listener directly.
An HTTPS deployment without this setting logs a startup warning and uses
the TCP peer address for rate limits.

Login permits five attempts per normalized email and source IP and 20 per
email across all IPs in a five-minute window. Excess attempts receive HTTP
429. Accounts behind a shared IP have independent quotas. Each platform
process runs at most two password checks, 16 public HTTP requests, and eight
exploration or RD rewrite requests at a time. A concurrent write to a busy
session receives HTTP 409.

The image health check requests `http://127.0.0.1:$PLATFORM_PORT/healthz`
(default 8766) on the same platform app, which also checks the database.
`python -m discovery.platform_web` and the image command both listen with
uvicorn; there is no separate health port. The proxy's header and body read
deadlines limit how long slow clients occupy public capacity.
