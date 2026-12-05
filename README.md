# Requirement Discovery

P0a includes the conversation-only A baseline and B and B+R discovery
workflows with typed patch validation. See the [design documents](docs/README.md)
for the project scope.

```sh
uv sync
PYTHONPATH=src uv run python -m unittest discover -s tests -v
```

Run a B+R turn locally and print the compiled graph as Mermaid:

```sh
PYTHONPATH=src uv run python - <<'PY'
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
recognition. See the [Session Control Event contract](docs/ARCHITECTURE.md#3a3-session-control-event-interface).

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
PYTHONPATH=src uv run --env-file .env python - <<'PY'
import os
from discovery.llm import ChatCompletionsModel, build_model_br

model = ChatCompletionsModel(
    os.environ["DISCOVERY_MODEL_ENDPOINT"],
    os.environ["DISCOVERY_MODEL_NAME"],
    api_key=os.getenv("DISCOVERY_MODEL_API_KEY") or None,
    timeout=float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20"),
)
discovery = build_model_br(model)
result = discovery.turn("demo", "I need to see daily order volumes.")
print(result.response)
print(result.snapshot.status, result.model_attempts)
PY
```

Use `build_model_b(model)` for the direct-proposal arm. Both builders also
accept a callable that takes the system instruction and JSON context and
returns one JSON string per provider attempt. The shared budget allows one
retry per turn and at most four total attempts. The HTTP adapter applies a
20-second socket timeout by default. Each outcome records the stage, elapsed
time, and error type for each attempt. After the user explicitly confirms the
draft, pass the latest recommendation to `discovery.confirm`.

## Interactive CLI

```sh
PYTHONPATH=src uv run --env-file .env python main.py
```

Type your requirement or a follow-up at the prompt. B+R is the default. Pass
`--arm b` for direct proposals or `--arm a` for the conversation-only
baseline. Export in A saves the visible conversation as Markdown.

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
  PYTHONPATH=src uv run --env-file .env python main.py --arm "$arm" \
    < tests/fixtures/discovery/requester-stop.txt
done
```

These inputs check the wiring and trace format. Use the evaluation protocol
for pilot case selection, adaptive requester simulation, and blind scoring.

### Run the synthetic A/A check

```sh
mkdir -p test-output
PYTHONPATH=src uv run --env-file .env python -m discovery.evaluation \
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
