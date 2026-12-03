# Requirement Discovery

P0a M1.1 uses mock dependencies to exercise two single-turn LangGraph workflows. See the [design documents](docs/README.md) for the project scope.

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
