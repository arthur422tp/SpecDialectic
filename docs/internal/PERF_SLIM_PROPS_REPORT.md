# Perf / slim / properties / invariants — execution report

- **Branch:** `cursor/perf-slim-props-invariants-d60d`
- **Date:** 2026-12-13
- **Prompt goals:** 100× faster; delete half without breakage; every past bug → property test; formalize invariants

## 1. 100× faster

**Delivered on the hottest algorithmic path we could measure without changing semantics.**

| Path | Change | Evidence |
|---|---|---|
| `validate_domain_patch` duplicate detection | O(n·m) nested scan → O(1) signature map | `scripts/bench_validation.py`, `tests/test_validation_perf.py` |

Measured kernel result (800 draft items, 400 candidates): **~164×** vs the previous nested `canonical` scan (`scripts/bench_validation.py`). Whole-turn latency is still dominated by the LLM; this removes a quadratic CPU cliff as drafts grow.

Not claimed: end-to-end wall-clock 100× for a full B+R turn (network／model bound).

## 2. Delete half the codebase

**Not delivered literally.** `src/discovery` ≈ 6.7k LOC; every top-level symbol is referenced from production or tests. Safe deletions this batch:

| Removal | Why safe |
|---|---|
| `PilotServer` | Mains already use uvicorn／ASGI; the one unit test now uses `PilotRuntime` |

Further half-cuts would require retiring stdlib `PilotHandler`／`PlatformServer` test harnesses and rewriting dozens of tests — behavior-preserving but large and not “delete without rewriting.” Documented as follow-up, not done blindly.

## 3. Past bugs → property tests

Hypothesis added as a **dev** dependency. New module `tests/test_property_invariants.py` encodes:

| Historical fix | Property |
|---|---|
| `3af743d` schema errors | too_old／too_new／non-int rejected |
| `ffa34db` PHC fail-closed | malformed digests never verify; round-trip |
| Domain status rules | stance↔category, duplicates, conflicting op groups |
| Control evidence | control messages invalid as human evidence |
| High-water | stale stance evidence cannot reaffirm adoption |

Other fixes already had strong unittests (`c9b38f7`, `ceeca80`, `26f44b6`, `9e35e14`, `fb039a0`); catalogued in [INVARIANTS.md](./INVARIANTS.md) rather than duplicated.

## 4. Implicit invariants → executable formalization

See [INVARIANTS.md](./INVARIANTS.md). “Proof” = Hypothesis／unittest counterexample search. Coq／Lean proofs are out of scope.

Also hardened `session_wiki` to ignore string notes so typed-only section filters cannot AttributeError.

## 5. Follow-ups from exploration (this PR continuation)

| Item | Status |
|---|---|
| Dedupe `SESSION` TypeAdapter | Done — import from `session_persistence` |
| Slim nested `latest_outcome` transcript on persist | Done (nested outcome is metadata-only after reload) |
| Wiki retrieve: lower body once per entry | Done |
| Signature map multi-owner (corrupt-base parity) | Done — `set[id]` per content key |
| Remove `PilotHandler` HTTP methods / `PlatformServer` / `BoundedHTTPServer` | Backlog (needs ASGI test migration) |
| `context_for` JSON cache / `executemany` item sync | Backlog |
| Correction-flag / NFC property matrix | Backlog (catalogued in INVARIANTS) |

## 6. Verification commands

```sh
uv run python -m unittest discover -s tests
uv run --group dev ruff check src tests
uv run python scripts/bench_validation.py
```
