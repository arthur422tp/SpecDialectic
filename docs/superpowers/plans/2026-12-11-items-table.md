# Items Table Normalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Persist current-draft `RequirementItem` rows in `discovery_items`, keep slim `discovery_sessions.state` with only string notes in `snapshot.items`, and bump `state_schema_version` to 4 — without changing graph／API／interrupt／SSE／CAS 409 or handoff snapshot semantics.

**Architecture:** Mirror messages／events hydrate pattern, but sync items as a **replace-set** each explore commit (`DELETE` all rows for the session, then `INSERT` current typed items with `sequence` 0..n-1). Domain `Snapshot.items` stays `RequirementItem | str`; notes remain in jsonb and append after typed items on hydrate.

**Tech Stack:** Python 3.11, unittest (`uv run python -m unittest …`), ruff, PostgreSQL／psycopg.

## Status

- [x] Task 1: Documentation unlock
- [x] Task 2: Persistence helpers + schema gate
- [x] Task 3: Migration `010`
- [x] Task 4: Wire Platform restore／commit
- [x] Task 5: Final verification + design checklist

Spec: `docs/superpowers/specs/2026-12-11-items-table-design.md`
