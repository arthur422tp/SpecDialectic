# Implementation Plan

- **Document version:** 1.1.0
- **Design package:** v1.1.0
- **Doc status:** `planning-record` — M1 prototype implemented; human validation deferred
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) §10–11; [EVALUATION.md](./EVALUATION.md) controls protocol.

## 0. Scope lock

P0a M0–M2 defines the research acceptance scope. B and B+R are mandatory for prototype and comparisons; C/D is optional M3. A strong baseline remains. The next engineering milestone is the bounded RD handoff pilot in §6. Use CLI for engineering replays and a minimal B+R browser surface for the human pilot. The existing prototype uses in-memory state and local traces with Python/Pydantic/LangGraph. Graph topology first is an engineering sequencing decision; do not use real evaluation cases to tune early mocks.

## 1. Milestones and exit checks

| Milestone | Deliverable | Exit evidence |
|---|---|---|
| M0 | Step 0 authorized sampling, baseline adapter, frozen cases/protocol, simulator/judge/normalizer, A/A | Document opportunities, aggregate noise, thresholds, judge limitations |
| M1.1 | B and B+R LangGraph topology with mock functions | Test every route and END; repeat invocation on same session; completion confirmation/pause/reopen tests |
| M1.2 | Domain types, repository, typed op validator | Evidence binding, reason provenance, partial invalid ops, no-op and stable IDs tests |
| M1.3 | Model adapter, direct B and separate B+R extraction/review/planning | Structured outputs, attempt cap, safe fallbacks, no artificial completion |
| M1.4 | CLI, session commands, trace and Markdown export | Multi-turn walkthrough, actual saved state, unknowns and human decision reasons |
| M2 | A/B/B+R paired pilot and early real users, blind RD | Reproducible results, user teach-back, RD next action, cost and negative cases; explicit phase decision |
| M3 (optional) | C if targeted errors; D only with shadow evidence; optional A+N | Separate comparisons; no feature merely for completeness |

M0 preparation and M1.1 mocks can proceed in parallel; freeze pilot settings before measured comparison. M0 data need not block mock topology development, but missing authorization must be reported before experiment.

## 2. M0 tasks

1. Sample 15–20 actual RD clarification questions (authorized only), classify per EVALUATION §1.1; note decision-changing/reaffirming dialogue. If unavailable, mark blocked; no fabricated base rate.
2. Freeze 8–12 paired scenarios, ≥3 state-stress, balanced preference/technical unknown/stopping cases; split pilot/held-out; hide scoring labels.
3. Shared model adapter, exact settings, attempt counts, bounded timeouts, JSONL trace; strong A prompt, one-main-question rule, natural stopping and alternatives.
4. Build simulator, transcript judge, count, common normalizer, missing-output paths; calibrate on development. Run A/A and freeze aggregate noise-informed interpretation threshold. Recruit consenting novice requesters and blind RD for early pilot; no coaching or unauthorized data.

### M0 implementation status

The [M0 handoff](./PILOT_CASES.md#m0-handoff) records the checked candidate
version, A/A results, and remaining formal exit checks.

The user approved public-source Step 0 review and independent AI RD scoring
for the current prototype. Use those results for engineering iteration.
The authorized workplace sample, human RD calibration and real-user pilot
are deferred until the platform is ready for human testing.

- A runs through the same CLI and model adapter as B and B+R. Its model context
  contains only the visible conversation. The shared trace format supports
  replay of scripted engineering inputs.
- Three synthetic smoke cases cover a decision with an external verification
  owner, a scope correction and a requester stop. The
  [pilot shortlist](./PILOT_CASES.md) adds ten candidates and draft reference
  targets. Its provenance audit includes comment creation timestamps and links. The
  four-case held-out registration is recorded separately. The formal freeze
  still needs independent human RD calibration and approved preregistration.
- The A/A engineering runner reads a versioned synthetic development manifest,
  records its hash and runs two fresh A sessions per case. It exercises adaptive
  simulation, blind transcript scoring, common normalization and paired noise
  summaries. The paired development mode runs A/B/B+R through the same case,
  budget and scoring path, preserving failures and explicit confirmation.
  Formal pilot calibration and independent RD review remain pending.
- Step 0 has an exploratory convenience sample of 15 public maintainer
  clarifications from Ruff, uv and Polars, classified by one AI reviewer.
  Twelve were classified as requester-resolvable upfront and three as
  requiring technical investigation. The sample supports development rubric
  checks. An authorized sample from the target RD/requester workflow and a
  representative opportunity estimate remain open.

## 3. M1 tasks

**Start with topology:** `graph.py`, `state.py`, `nodes.py`, `tests/test_graph.py`. Inject mock dependencies. B load → proposal → validate → commit → render. B+R load → extract → validate → review → conditional planner/summary/defer/fallback → commit → render. Use conditional edges; user wait outside graph. Test extraction failure, review/plan failure, valid empty patch, CONTINUE/CONVERGED/BLOCKED, user stop, cap and confirmation bound to latest reviewed turn/revision. No unbounded graph loop; no `interrupt()` or checkpoint initially.

- Implement domain and repository: server IDs, immutable preview, separate evidence axes/high-water marks, current-proposition binding, decision reason evidence, open question resolution, per-op parsing and conflict group rejection.
- Build B direct proposal (one ordinary call), B+R extraction, reviewer and planner/reply (three normal calls, ≤4 total attempts). Prompts shared core, reviewer separate. Model cannot mutate repository or authorize completion. Independent valid patch may survive B+R review failure, but not pass. D not implemented here.
- Add CLI explicit confirm/pause/resume/export, commit outcome and renderer, chosen question record, native exporter. Confirmation must reference same latest reviewed outcome; any new natural language input invalidates prior recommendation. Draft always exportable. No formal handoff or readiness label.
- Add mock unit tests and semantic fixtures; confirm A sees no typed state or hidden rubric. Check original goal and changed/reaffirmed choice preserved. Run smoke sessions with synthetic prompts before measured pilot.

### M1.2 closeout and M1.3 follow-up

- M1.2 exit checks are covered by the domain and graph tests. The in-memory
  repository commits independent valid operations, preserves stable item IDs
  and revision semantics, and binds human stance, verification and rationale
  to message evidence. Rejections keep their existing reason and report the
  specific status rule when applicable.
- M1.3 has a model adapter, runnable B/B+R graphs, structured reviewer findings
  and required model-backed action modes. A targeted live API check distinguished
  a recording gap from a consequential requester choice, and separately verified
  B's action mode. The four-attempt cap remains. Multi-turn effectiveness is
  evaluated in M2.

## 4. M2 and optional M3

Run frozen paired A/B then B+R with same manifest; report A/A, raw residual count, sustained-resolution curves, evidence and state failures, decision evolution/ownership, action utility, premature stop/over-questioning, latency/cost, normalization and judge calibration. 3–5 consenting target users with real authorized tasks, no prompt instruction, using the B+R pilot web interface; collect their unaided original goal, current choice/reason, unknowns and blind RD next action. Record reluctance to send and negative cases. Small sample exploratory, not statistical validation. Apply EVALUATION §10 decision; residual tie with only artifact improvement or unconfirmed decision-formation evidence requires ITERATE, not automatic GO. If unavailable disclose, do not claim product validation.

M3: C only with target opportunity evidence; D only with SHADOW evidence and C, ≤1 repair and ≤4 attempts. D Turn Critic distinct from required Discovery Reviewer. Optional A+N if B beats A. No mandatory ranking or reviewer stacking. Select held-out comparison before access.

The browser surface and configurable role and assignment budgets are available
for engineering checks. Before recruitment, deploy the browser interface behind
HTTPS with an access code, verify it from a participant device, and rehearse a
full B+R session. Document the provider and trace access and retention for the
pilot. Human RD calibration and the measured-run freeze remain pending.

**Feature freeze (DD-034):** Do not start P0b／P0c／P1 product work or further
state-blob table splits until M2 evidence and an explicit phase decision exist.
Operational checklist: [M2_EVIDENCE_RUNBOOK.md](./M2_EVIDENCE_RUNBOOK.md).

## 5. Open prerequisites and limits

Actual provider/model/version, prompts, data consent and storage, fixtures, practical thresholds, reviewer rubric, cost limits, recruitment and human annotators remain open. No schedule or empirical result promised. Project Wiki remains a P1 target, and workspace-wide Wiki remains unscheduled. Formal gates and version semantics remain in ROADMAP. This v1.1.0 plan reconstructs v1.0.0 from accessible source and adds topology-first sequencing and real pilot.

## 6. Next milestone: persistent RD handoff pilot

**Status:** Implemented in the Compose platform. The separate development pilot
still uses in-memory state. The platform adds identity and restart recovery
around one requester-to-RD handoff per discovery session.

1. Add Docker Compose for the app, PostgreSQL and migrations. Preserve database
   data across ordinary restart and run migrations on an empty database.
2. Add login and server-side access checks. Store accounts, workspaces,
   projects and memberships. Bind the requester and assigned RD to the review.
3. Persist discovery sessions, messages, draft state and immutable handoff
   snapshots. Save the RD's raw notes, approved reply, and requester
   acceptance or return against the exact submitted version.
4. Verify that two accounts can complete the handoff and resume it after a
   Compose restart. Verify that another account cannot access or modify it
   and that later draft edits do not change the submitted snapshot.

The platform includes a source-backed Session Wiki and manually published
Project and workspace rules, with OKF v0.3 download at all three scopes.
Cross-scope promotion and richer retrieval remain later work as defined by
[ROADMAP §3.1](./ROADMAP.md#31-scope-and-requirements-from-spec-54-fr-010--fr-011).
The P0a evaluation and the later formal dual-gate acceptance remain defined
in SPEC and ROADMAP.

## 7. Daily Session OKF and scoped retrieval

Each session has one dated OKF journal concept per Taipei calendar day with
recorded activity. PostgreSQL appends timestamped draft changes, published
RD replies and requester dispositions. Each record identifies the draft or
submitted revision. Earlier days and same-day changes remain available.
The latest draft and submitted snapshot still have their own lifecycle.

Discovery retrieves recent relevant entries from the same session and
loads the applicable Project and workspace rules before extraction. The
first implementation ranks the most recent 40 entries with lexical overlap
and supplies up to three excerpts as historical reference. The RD journal
excludes requester draft changes made after submission. Older platform
sessions can still export their existing snapshot. Journal entries begin
when this feature records a new event.


## 8. Interim strategy for engineering

Use B as the working comparison and provisional exploration strategy while
the platform is prepared for human testing. Keep A as a baseline and B+R
available for convergence experiments. The
[2026-12-06 AI requester and RD proxy pilot](../AI_PROXY_PILOT_2026-12-06.md)
records the interim evidence, failure modes and scope. Reassess against human
requester and RD feedback once the platform is available to participants.
