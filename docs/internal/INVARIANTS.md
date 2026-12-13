# Implicit invariants (executable formalization)

- **Last updated:** 2026-12-13
- **Status:** Living checklist — each invariant has an executable check in tests
- **Authority:** [DOMAIN_MODEL.md](../DOMAIN_MODEL.md), [ARCHITECTURE.md](../ARCHITECTURE.md)

This document states invariants that were previously implicit in validators, graph
gates, and persistence helpers. “Proof” here means **Hypothesis／unittest property
coverage that searches for counterexamples**. Full machine-checked proofs (Coq／Lean)
are out of scope for this repo.

## Domain patch

| ID | Informal statement | Formal sketch | Check |
|---|---|---|---|
| INV-D1 | Stance categories require a non-`not_applicable` stance; others forbid human stance | `(category ∈ STANCE_CATEGORIES) ↔ (stance ≠ not_applicable)` | `tests.test_property_invariants` |
| INV-D2 | Human stance requires stance evidence; non-human stance forbids it | `bool(stance_evidence) ↔ (stance ∈ {adopted,rejected})` | `check_fields` + property tests |
| INV-D3 | Reported verification requires verification evidence and an owner | `verification = reported_verified ↔ bool(verification_evidence)` and owner rules | `check_fields` |
| INV-D4 | Conflicting `op_id` or target groups reject every member; independent ops may commit | ∀ ops sharing id/target: rejected together | property + `test_domain` |
| INV-D5 | Canonical duplicate `(category, NFC(content))` among distinct item ids is rejected | `signatures` injective by content key | property + indexed validator |
| INV-D6 | High-water marks: rebinding human stance／reported verification needs newer evidence (unless correction) | `support_seq > high_water ∨ correction∧same_commitment` | `HighWaterInvariantTests` |
| INV-D7 | Control／assistant messages are not valid human evidence | evidence ids ⊆ non-control user messages when human | `test_control_messages…` |

## Persistence / schema

| ID | Informal statement | Formal sketch | Check |
|---|---|---|---|
| INV-P1 | Readable sessions have `state_schema_version == STATE_SCHEMA_VERSION` | `version ≠ current ⇒ UnsupportedStateSchema` | schema property tests (fix:3af743d) |
| INV-P2 | Persist strips messages／events; items keep only string notes | `session_state_for_persist` postcondition | `test_session_persistence` |
| INV-P3 | CAS explore commit is atomic w.r.t. messages／events／items writes | conflict ⇒ no INSERT／sync | `test_platform_messages` |

## Graph / checkpoint

| ID | Informal statement | Formal sketch | Check |
|---|---|---|---|
| INV-G1 | Session `thread_id` is not overwritten by caller `configurable` | after merge, thread stays session id | `test_checkpointing` (fix:ceeca80) |
| INV-G2 | Model attempts reset each turn (Overwrite) | turn start clears channel | `test_graph_checkpoint` (fix:26f44b6) |
| INV-G3 | New user message abandons pending interrupt | pending lookup／confirm cleared | `test_interrupt_gates` (fix:c9b38f7) |
| INV-G4 | Shared graph access is serialized per session | overlapping explore／view safe | `test_graph_cache` (fix:9e35e14) |

## Auth

| ID | Informal statement | Formal sketch | Check |
|---|---|---|---|
| INV-A1 | Malformed PHC password digests never verify | `¬well_formed(digest) ⇒ verify=false` | password property tests (fix:ffa34db) |
| INV-A2 | Password updates use compare-and-swap | stale hash ⇒ no silent overwrite | `test_platform_login_lifecycle` (fix:fb039a0) |

## Counterexample search policy

1. Prefer Hypothesis `@given` over single fixtures when the space is large.
2. A failing property is a counterexample — treat as a bug or tighten the invariant.
3. Do not weaken an invariant to make a test green without an explicit DD.
