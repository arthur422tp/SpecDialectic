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
