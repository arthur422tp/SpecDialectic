# AI-Guided Requirement Discovery & Negotiation Platform — Architecture

- **Document version:** 0.4.3
- **Design package:** v1.1.0 (planning baseline; no empirical validation)
- **Doc status:** `active-contract` — experiment-first architecture
- **Last updated:** 2026-12-11
- **Scope:** P0a only; supersedes v0.4.2
- **Authority:** [SPEC.md](./SPEC.md) v0.4.3; domain contracts in [DOMAIN_MODEL.md](./DOMAIN_MODEL.md), decision policy in [QUESTION_PLANNER.md](./internal/QUESTION_PLANNER.md), experiment protocol in [EVALUATION.md](./internal/EVALUATION.md).

## 0. Architecture decisions

| Decision | Status |
|---|---|
| Repository is sole authority; Graph State is working memory for a turn | accepted |
| B: one structured call for delta + direct action/reply | accepted / experimental comparison |
| B+R: independent Discovery Reviewer after validated candidate; separate planner/reply call | accepted product design; benefit experimental |
| Normal completion only after convergence recommendation and user confirmation | accepted for B+R |
| Per-operation validation, explicit source and human adoption, deterministic saved-state renderer | accepted |
| C filtering and D optional single-turn Turn Critic | experimental M3 |
| Persistent checkpoints, formal gates, cross-role concurrency, Wiki | deferred to [ROADMAP.md](./internal/ROADMAP.md) |

The two reviewer responsibilities are intentionally distinct. Discovery Reviewer assesses continuation value across the session. Turn Critic assesses candidate semantic quality and may trigger bounded repair. Neither is a human approver. No unbounded internal agent loop; no review of every human utterance as a permission condition.

## 1. System topology

```mermaid
flowchart LR
  U[CLI / experiment runner / pilot web] --> T[Turn service]
  T --> A[Strong chat A]
  T --> B[Discovery graph B or B+R]
  A --> L[Common model adapter]
  B --> L
  T <--> DB[(In-memory session repository)]
  B <--> DB
  DB --> X[Native Markdown exporter]
  T --> Z[Trace recorder]
  Z --> E[Evaluation runner]
  E --> J[Transcript judge]
  E --> N[Common transcript normalizer]
  N --> RD[Blind RD reviewer]
```

Turn service selects an arm from server-controlled configuration; never from LLM output. A gets conversation only; B+R uses same repository and validation as B. C/D reuse B if later activated. Session, run, case and arm contexts are isolated. The current B+R pilot and the RD invite prototype call bounded application operations and keep browser sessions in memory. The Compose platform is described in §6.1. Python/Pydantic/LangGraph; local files for traces. CLI permits explicit `pause`, `resume`, `export`, and for B+R `confirm_completion` commands. Ordinary natural language stop requests are respected regardless of arm.

## 2. State ownership and minimal execution contract

### 2.1 Graph state

Logical fields (implement only what an arm requires):

```python
class DiscoveryGraphState(TypedDict, total=False):
    session_id: str
    turn_id: str
    user_message: Message
    base: DraftSnapshot
    history: tuple[Message, ...]         # excludes current input
    question_history: tuple[QuestionEvent, ...]
    raw_proposal: object
    accepted_patch: RequirementPatch
    rejected_operations: tuple[OperationError, ...]
    preview: DraftSnapshot
    # B: direct action from proposal; B+R: reviewer and plan from preview
    review: DiscoveryReview | None
    action: DiscussionAction | None
    error: str | None
    committed_outcome: TurnOutcome
    response: str
```

Current user message gets server identity before analysis; history plus this message form evidence context. Preview is built on a copy of committed base. No domain mutation until commit. A's conversation records never expose typed state. Internal findings and unchosen alternatives are traces, not evidence or facts. Per-turn invocation; optional LangGraph checkpointer holds **execution** state only; committed domain state lives in application persistence (`discovery_sessions`). Turn-local `interrupt` is allowed for lookup／confirm; a session is many runs; business tables remain authoritative. No cross-turn message reducer. Long-running session runs stay out of this batch. FastAPI serves Pilot and Platform. SSE carries `progress` and plan `token` events; only the `done` view is committed UI state. C/D-specific fields added only if activated.

### 2.2 Repository boundary

`load_session(session_id) -> snapshot`; `commit_turn(session_id, turn_id, outcome) -> committed_outcome`; `export_snapshot(session_id) -> snapshot`. A stores conversation/outcome only. B/B+R store raw messages, semantic items, question events and outcome. Commit once per turn; material changes increment draft revision once. Session runner serializes turns. A process crash reruns the case with failure recorded; not a durable transaction system. SQLite optional only if user pilot needs restart recovery. No turn-replay idempotency, expected-revision conflict check, digest or context epoch in this single-process stage. Confirmation is a lightweight separate application command, not a formal lifecycle engine.

## 3. B — Minimal Discovery Graph (comparison arm)

```mermaid
flowchart TD
  S([START]) --> L[Load committed context]
  L --> P[Propose patch + direct action + reply]
  P --> V[Parse envelope; validate individual ops; preview]
  V -->|parsed| K[Commit turn]
  V -->|fatal proposal failure| F[Safe no-change]
  F --> K
  K --> O[Render actual saved changes and reply]
  O --> E([END])
```

One structured call by default. Invalid independent operations dropped and logged; valid empty patch normal. A valid envelope plus one malformed operation is not fatal. B uses direct policy (QUESTION_PLANNER §2) without explicit C filters. Reply is conversational only and does not claim saved state; deterministic renderer appends actual changes from commit. If target references a rejected add, clear target and log (B only); no implicit need to regenerate reply. Semantic errors remain possible and are evaluated. A/B support user-led stop and natural completion recommendations but are not given the B+R independent reviewer.

## 3A. B+R — Decision-guided Discovery Graph (product prototype)

```mermaid
flowchart TD
  S([START]) --> L[Load committed context]
  L --> X{Explicit stop or pause?}
  X -->|yes| P[Summarize current draft; pause]
  X -->|no| D[Extract typed patch]
  D --> V[Parse and validate; build preview]
  V -->|fatal failure| F[Safe no-change; not converged]
  V -->|valid preview| R[Discovery Reviewer]
  R --> Q{Review verdict}
  Q -->|CONTINUE| G[Question Planner and reply]
  Q -->|CONVERGED| C[Compose summary and recommend confirmation]
  Q -->|BLOCKED| B[Summarize blockers and next owner]
  Q -->|INCONCLUSIVE or error| W[Safe reply; no completion]
  G --> K[Commit turn]
  C --> K
  B --> K
  W --> K
  P --> K
  F --> K
  K --> O[Render committed reply and changes]
  O --> E([END])
```

| Stage | Contract |
|---|---|
| `load_context` | Load base, history and previous outcome; clear transient fields. |
| `extract` | LLM proposes typed changes with evidence; no chosen question required. |
| `validate_patch` | Parse operations independently; preview accepted subset on same base; no writes. |
| `review_discovery` | Independent prompt/call, reads preview and current input plus raw transcript; returns structured verdict, findings and reasoning, not patch or human approval. |
| `plan_and_reply` | One call for question planning and response generation; reads reviewer findings and preview. Select one relevant action (not necessarily a question), acknowledge current user request. For CONVERGED, summarize and recommend confirmation; BLOCKED, explain and defer. |
| `fallback` | Explicit stop, fatal proposal failure, review/plan failure handled without false success. |
| `commit_turn` | Commit once, record review and action outcome separately from domain changes. |
| `render_response` | Render actual saved changes, unresolved issues and recommendation; publish only after commit. |

Three calls in ordinary B+R turn (extract, review, plan/reply). Maximum **four total provider attempts**, including transport retries/format retries; no hidden retries. A retry is optional, not entitlement. For a non-substantive pause/export/confirmation a deterministic reply is sufficient. No fourth mandatory composer; planner and response generation share a call. If latency is unacceptable, compare a separately named combined reviewer/planner variant rather than secretly disabling the reviewer. The standard extraction call cannot mark a draft complete.

When the Reviewer identifies an answered open question still present in the
validated preview, it can mark a recording gap and cite the requester evidence.
One additional model attempt may revise only the cited open-question items when
the turn still has room for both repair and planning. The repair must use the
cited evidence and pass the existing typed validator against the validated
preview. A failed repair preserves the original preview and withholds a
convergence recommendation when that turn would otherwise converge.


### 3A.1 Review routing and completion

The Reviewer returns CONTINUE if a material, actionable discussion step remains; CONVERGED when no such PM/user step is identifiable and the current draft can support a useful next handoff conversation; BLOCKED when essential progress or a useful next-step recommendation depends on missing prerequisites; INCONCLUSIVE when evaluation cannot be made reliably. Runtime parsing or provider failure maps to INCONCLUSIVE. The contract is qualitative, not a field-completeness score. External RD investigations alone do not force more user questions; CONVERGED may contain clearly disclosed technical unknowns. If there is still a valuable user-actionable issue, route CONTINUE even when external unknowns exist.

Planner may identify inconsistency in a finding; it may answer the user's explicit request, defer, or safely abstain, but cannot independently upgrade verdict to CONVERGED. A CONVERGED output must contain no substantive follow-up question beyond requesting confirmation; if the planned response conflicts or cannot be produced, downgrade to INCONCLUSIVE, not PASS. Do not present unsupported claims or automatic acceptance. Commit review only as recommendation tied to exact preview and returned outcome. Review never authorizes patch. If a structurally valid proposed item is semantically disputed, surface uncertainty; do not present it as established fact. Existing domain validation still applies.

### 3A.2 Session-level loop (not one long-running run)

```mermaid
stateDiagram-v2
  [*] --> Exploring
  Exploring --> Exploring: new message / CONTINUE
  Exploring --> AwaitingConfirmation: CONVERGED + summary committed
  Exploring --> Paused: user pause / BLOCKED / INCONCLUSIVE / budget stop
  AwaitingConfirmation --> Completed: explicit confirm same latest outcome
  AwaitingConfirmation --> Exploring: new substantive message / decline
  AwaitingConfirmation --> Paused: pause
  Paused --> Exploring: resume / new message
  Completed --> Exploring: explicit reopen / new substantive message
```

A session may span many runs. One user message starts one run. Lookup and confirm may `interrupt` before END; `Command(resume=…)` continues that same run until END. A new message abandons any pending interrupt and starts a new run. CLI waits externally between completed runs and invokes the graph on the next user input. No fixed number of user turns. Experiment reply cap is separate from product policy. Explicit confirmation references latest committed review outcome (turn ID and resulting draft revision) and may not contain new requirements; ordinary message, even if revision unchanged, invalidates previous recommendation. A new message must be reviewed before a new completion. If a user explicitly confirms without new content, service records completion without calling a model; stale or absent recommendations cannot be confirmed. Allow draft export at any time, including paused, incomplete or failed review; never mark this as completion. User can request resume even after completion. These are session-control labels, not formal RD readiness, version submission or human approval workflow.

### 3A.3 Session Control Event interface

Both graphs receive an optional `SessionControlEvent` before routing out of
`load_context`. The turn service constructs the event. An extraction, planning,
or review result cannot emit an application control event.

| Kind | Source | Effect |
|---|---|---|
| `pause`, `stop` | `command` or `user_message` | Outside the graph: commit a paused turn, clear the active recommendation, and bypass discovery nodes |
| `budget_stop` | `experiment` | End interaction without creating completion |
| `confirm` | `command` | Primary path is turn-local interrupt resume: `Command(resume=…)` continues the same turn run and validates the latest recommendation's reviewed turn ID and draft revision. If there is no checkpoint or pending interrupt, fall back to `DiscoveryGraph.confirm`. Pause／stop and the session-control `resume` row stay outside the graph |
| `resume` | `command` | Outside the graph, clear the recommendation and return to exploring |
| `export` | `command` | Reserved for a future command adapter. The current snapshot read is side-effect-free |

Natural-language pause and stop record the original user message and its
`message_id`. The current recognizer matches explicit standalone requests in
English or Chinese. It leaves ambiguous, quoted and mixed-content messages on
the ordinary discovery path. A host can inject
`control_intent(text) -> "pause" | "stop" | None` to broaden recognition. Keep
the classifier independent from the draft and restrict its result to these two
user intents. The turn service retains authority over commands, budget stops
and confirmation binding. Control events cannot supply human evidence for
typed requirement changes. The in-memory session retains the latest control
event and the latest committed turn outcome.

## 4. Optional experiments (C / D)

### 4.1 C — Explicit eligibility filtering

Compare B→C after B trace shows nontrivial repeated, answered, wrong-owner, deferred or unmet prerequisite questions. Generate at most 3 ordered candidate actions on a common patch, validate and select first eligible. Each has own full reply; no added weighted ranker. If none qualifies, use safe non-question action. Candidate and target updates cannot rely on rejected operations. Only selected delivered question enters history. See QUESTION_PLANNER §4.

### 4.2 D — Turn Critic modes

OFF default, SHADOW offline replay of generation-time context (no changes), ACTIVE in D after evidence and C. Critic checks unsupported assumptions, intent drift, candidate action quality and contradictions. This is the old semantic Reviewer, not B+R convergence node. Compare C vs D; no automatic stacking on B+R. One immutable candidate identity + base revision per review; changed candidate gets new identity. No digest needed. A PASS only approves semantic candidate within experiment, not facts, consent, session convergence or formal gates.

### 4.3 Bounded repair

```mermaid
flowchart TD
  V[Validated candidate and selected action] --> R[Critic]
  R -->|PASS| K[Commit]
  R -->|repairable| J[Repair once from original base]
  R -->|global reject or failure| F[No change]
  J --> X[Revalidate and reselect]
  X -->|valid and budget| Y[Critic on new candidate]
  X -->|invalid| F
  Y -->|PASS| K
  Y -->|other| F
  F --> K
```

ACTIVE maximum four provider attempts in total including retries and any composer. Partial patch: drop rejected operations and dependent metadata/reply; rebuild from original base, revalidate and re-review new candidate. If dependencies cannot be safely separated or budget insufficient, no change. Do not commit intermediate candidates, reuse prior PASS, fabricate missing human facts, or silently treat timeout as approval. Structural per-operation validation is separate from this semantic repair. A future B+R plus Critic configuration would need a distinct experiment and explicit budget; not implemented now.

## 5. Turn consistency and failure

Fatal extraction failure: commit user input and safe no-change reply. Individual invalid operation: discard only affected operations; log. B+R reviewer/plan failure after structurally valid preview: keep independent structurally valid changes, mark review INCONCLUSIVE, use deterministic grounded summary, no claim of approval; if outcome cannot be assembled safely, fall back to no-change. Reviewer/plan failure must not be recorded as CONVERGED. D Critic failure uses no-change because its role is semantic candidate acceptance. No intermediate writes. Question events record actually returned main question, not candidate or user-read guarantee. No transaction held during model calls. Local trace records attempts, timeouts, rejected operations, selected action, review findings, disposition and current revision. No secret data sent without consent.

Latency targets in SPEC §9.1 are provisional. Sync CLI first; structured partial JSON is not a meaningful text stream. Measure end-to-end from input to committed reply; do not count artificial progress as first meaningful text. SSE `progress` and `token` events are provisional; only the `done` view is committed UI state.

## 6. Export and evaluation architecture

Native export reads committed snapshot, known/unknown status, human-supported decision reasons, provenance and session outcome. A native output is chat brief. Primary judge only reads anonymized visible transcript and frozen reference targets, not hidden state or reviewer findings. Same transcript normalizer for common brief to RD; native outputs separate secondary. Record raw events and model settings for replay. Pilot participants use the B+R web interface and do not receive evaluator labels.

### 6.1 Persistent RD handoff pilot

Docker Compose runs the web app and PostgreSQL with a persistent volume.
A migration step prepares the schema before the app starts. The application
owns login sessions and authorization. It derives capabilities from workspace
and project membership and the assignment on the handoff. The same user may
have different capabilities in different projects.

Persist workspace, project and discovery session ownership, committed
conversation rows, draft state, immutable submitted revisions, the assigned RD
reviewer, the RD's original notes and published reply, and the requester's
disposition. On the platform, committed conversation messages are stored in
`discovery_messages` (append-only). Committed `question_events` are stored in
`discovery_question_events` (append-only). Current-draft `RequirementItem` rows
are stored in `discovery_items` and replace-set synced on each explore commit.
`discovery_sessions.state` holds the rest of the `Session` jsonb without embedding
the message list, the event list, or typed item objects; string notes may remain
in `snapshot.items`. Loads join the slim state row with ordered message,
question_event and item rows and hydrate into `Snapshot.messages`,
`Snapshot.question_events` and `Snapshot.items` (typed items then notes) for
graph, export and views. `handoffs.items` remains the submitted-revision jsonb
snapshot. Each submitted revision binds the source session,
draft revision, requester and submission time. RD drafting reads that snapshot
and leaves publication to the assigned RD. Requester disposition references the
published reply. These business records allow restart recovery while the graphs
continue to run as bounded invocations.

The Session Wiki projects committed state and the RD response. The assigned RD
receives the submitted version. Project and workspace rules use separate relational
tables with scope authorization and revision checks. The platform exports all three
as OKF bundles. Published Project and workspace rules are scoped references
for the Discovery graph. [ROADMAP §3.1](./internal/ROADMAP.md#31-scope-and-requirements-from-spec-54-fr-010--fr-011)
defines the Session, Project and workspace-wide knowledge boundaries.

### 6.2 Daily Session OKF and retrieval

A discovery session owns one OKF bundle with a journal concept for each
Taipei calendar day with recorded activity. PostgreSQL appends timestamped
records for committed draft changes, published RD replies and requester
dispositions. Multiple events on the same day appear in one dated file.
Later updates preserve earlier entries and their original message evidence.
The conversation, submitted revision and published reply remain authoritative.

A bounded LangGraph retrieval node runs after loading the session and before
extraction on a substantive turn. It selects recent relevant Session excerpts and loads the current Project
and workspace-wide Global rules. It passes them as labeled reference context to extraction, review
and planning. The RD view remains bounded by the submitted snapshot and its
published review. Do not retrieve another session's private concepts or let
retrieved content substitute for requester adoption or RD verification.
Session Wiki updates derive from committed records. Publishing or promoting
shared Project or Global knowledge remains an authorized operation.

## 7. Minimal module layout / implementation order

```text
src/discovery/
  graph.py          # B and B+R builder, deterministic routing
  state.py          # per-turn typed state
  nodes.py          # load, extract, validate, review, plan, commit, render
  domain.py         # typed state and patch validator
  repository.py    # isolated in-memory sessions
  planner.py       # action/review contracts and prompt helpers
  llm.py           # shared adapter, attempt cap, timeout
  export.py        # committed-state renderer
  runner.py        # CLI/experiment service
  evaluation.py    # transcript/normalizer/metrics
 tests/
```

First mock graph routes, then schemas/validator/repository, then model adapter and prompts; integrate CLI and baseline runner. Avoid prebuilding optional C/D modules or deferred interfaces. Milestones in IMPLEMENTATION_PLAN.

## 8. Target architecture (moved)

[ROADMAP.md](./internal/ROADMAP.md) §1–3 remains authority for formal role-specific graphs, dual gates and project knowledge. Neither readiness nor Wiki is needed for P0a.

## 9. Verification

| Fixture | Required behavior |
|---|---|
| A/B/B+R isolation | A lacks typed state; different sessions and arms isolated |
| Mock routing | CONTINUE returns question or other action; END reached every turn |
| Valid empty patch | No revision bump; may still have useful action |
| Partial invalid operation | Valid independent subset saved; rejected ops traceable |
| High-value PM question | CONTINUE; planner uses reviewer finding |
| Only RD-owned technical unknowns | No forced PM guessing; CONVERGED with disclosed next steps or BLOCKED if essential |
| Preference change / reaffirmation | Stable ID and adoption evidence preserved; no invented reason |
| User pause/export | No forced interview; not falsely completed |
| Review timeout / planner mismatch | INCONCLUSIVE or safe pause, no PASS |
| Confirmation | Requires latest matching CONVERGED outcome; new message invalidates prior recommendation |
| Resume/reopen | Next graph uses latest committed state |
| D repair (optional) | No stale PASS; shared cap, revalidate and re-review |
| Native export | Faithful committed state with unknowns; not formal submission |

Engineering tests verify control flow, not superiority. Reviewer judgments remain fallible; user and RD evidence in EVALUATION is necessary.

## 10. Revision history

- 0.4.3: add B+R, explicit independent convergence review and session loop; separate old Turn Critic; preserve B and deferred product boundaries. Reconstructed from accessible v0.4.2 text, not a byte-for-byte edit.
- 0.4.2: v1.0.0 baseline; project-scoped Wiki deferred, per-operation validation and experiment-first graph.
