# AI-Guided Requirement Discovery & Negotiation Platform — Domain Model

- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `active-contract`
- **Last updated:** 2026-12-11
- **Scope:** P0a only
- **Authority:** [SPEC.md](./SPEC.md) v0.4.3; [ARCHITECTURE.md](./ARCHITECTURE.md) v0.4.3. Supersedes v0.2.2.

## 0. Principles

保存需求的語意演化，而非每輪重寫文件。AI 提議、後端驗證、人類保有決策權。Independent review is not evidence of adoption or verification. No formal version, gate, membership, Decision Ledger, Wiki schema or generic relationship engine in P0a. Types below are logical Python contracts; implementation can use Pydantic v2 with discriminated adapters and supplied-field tracking.

## 1. Aggregate and ownership

One session corresponds to one exploratory draft; A has conversation/outcome only. Repository owns `Message`, `DraftSnapshot`, `RequirementItem`, `QuestionEvent`, `TurnOutcome`, B+R session status. Graph owns temporary proposal, validated preview, `DiscoveryReview`, action and optional D candidate/critic result. Trace stores before/after or reconstruction data, rejections, original generation context and review; it is not the authoritative store. Raw messages remain unchanged. No event sourcing engine or item history table.

## 2. Semantic state

### 2.1 Granularity

One item is an independently revisable proposition, not a sentence or checklist slot. Split facts and preferences when their evidence/owners can differ. Preserve units, qualifiers, negation, temporal conditions. Keep original problem and goal separate from current solution choice.

### 2.2 Types

```python
class ItemCategory(StrEnum):
    PROBLEM = "problem"
    OBJECTIVE = "objective"
    REQUIREMENT = "requirement"
    CONSTRAINT = "constraint"
    ASSUMPTION = "assumption"
    DECISION = "decision"
    OPEN_QUESTION = "open_question"
    CONTEXT = "context"

class SourceType(StrEnum):
    HUMAN = "human"
    AI = "ai"

class Stance(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    EXPLORING = "exploring"
    PROPOSED = "proposed"
    ADOPTED = "adopted"
    REJECTED = "rejected"

class Verification(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    UNVERIFIED = "unverified"
    REPORTED_VERIFIED = "reported_verified"

class VerificationOwner(StrEnum):
    PM = "pm"
    RD = "rd"
    EXTERNAL = "external"
    UNKNOWN = "unknown"

class RequirementItem:
    id: str                         # server stable ID
    category: ItemCategory
    content: str
    source: SourceType              # current proposition origin
    evidence_ids: tuple[str, ...]
    stance: Stance
    stance_evidence_ids: tuple[str, ...]
    verification: Verification
    verification_evidence_ids: tuple[str, ...]
    verification_owner: VerificationOwner | None
    verification_owner_label: str | None  # requester-provided owner name or role
    revision: int                   # starts at 1
    # Optional for stance-applicable items only:
    decision_reason: str | None
    decision_reason_evidence_ids: tuple[str, ...]

class DraftSnapshot:
    session_id: str
    draft_revision: int             # starts at 0
    items: tuple[RequirementItem, ...]
```

`stance` applies only to REQUIREMENT, CONSTRAINT, DECISION; other categories always NOT_APPLICABLE. ADOPTED/REJECTED need explicit human evidence; vague assent remains exploratory. AI-origin proposal can be adopted by a human while source stays AI; a substantively different human choice may change source. ADOPTED is not PM formal sign-off or feasibility. `verification` is independent: NOT_APPLICABLE owner null; UNVERIFIED or REPORTED_VERIFIED needs owner (UNKNOWN allowed); REPORTED_VERIFIED requires human explicit report and source. Never system-verified from mere assertion or LLM. UNVERIFIED/N/A do not retain current verification evidence. Evidence IDs reference raw same-session messages, not candidate findings. IDs alone do not establish semantic entailment.

Decision rationale is optional; only preserve a reason the human actually articulated/endorsed, with human evidence IDs supporting the current decision. AI rationale may appear in proposal/context (source AI), not as the user's reason. No reason → null and empty reason evidence; do not force a reason question for every item. Retain prior reasons in trace; when proposition or choice changes, explicitly bind or clear current reason. Stance and reason fields not applicable on non-stance categories. No separate DecisionEvent table: raw messages and before/after traces supply evidence for evaluation.

OPEN_QUESTION resolves via same-ID revise into appropriate DECISION/REQUIREMENT/CONTEXT (or context for explicit withdrawal), with new evidence and compatible status. Deferred question stays OPEN_QUESTION. Export only current OPEN_QUESTION as open, plus separate unverified facts. QuestionEvent is not an open business item by itself.

### 2.3 Example

| Statement | Category / stance | Verification | Meaning |
|---|---|---|---|
| PM: 每天看報表太花時間 | PROBLEM / N/A | N/A | Initial pain |
| AI: 可以每五分鐘推播 | DECISION / PROPOSED | N/A | Not adopted |
| PM: 每天九點摘要就好，因為當天會議才用 | DECISION / ADOPTED | N/A | Human reason with evidence |
| PM: API 應該每分鐘更新 | ASSUMPTION / N/A | UNVERIFIED / RD | Technical unknown |
| PM: IT 說測過正式資料權限 | CONTEXT / N/A | REPORTED_VERIFIED | Human-reported, not system verification |

If PM compares but retains original immediate-alert preference with rationale, record reaffirmation (trace or genuinely new reason), not artificial scope change.

## 3. Messages, questions and provenance

```python
class Message:
    id: str
    turn_id: str
    role: Literal["user", "assistant"]
    sequence: int                  # server monotonic within session
    content: str

class QuestionEvent:
    id: str
    turn_id: str
    message_id: str
    text: str
    target_item_id: str | None
```

Assign current human message ID before proposal and commit it with outcome. Evidence cannot reference other sessions/arms, unshown proposals, reviewer findings or internal reasoning as human evidence. Actual returned main question only; event matches reply; no claim user read. B+R reviewer suggestions that were not asked go only to trace. A questions may be annotated afterward but never inject typed metadata into baseline. A different question about same item is not necessarily duplicate. C target metadata optional §6 and QUESTION_PLANNER §4; no generic dependency system now.

## 4. Typed incremental patches

### 4.1 Proposal

```python
class AddItem:
    op: Literal["add_item"]
    op_id: str
    item: NewItemFields

class ReviseItem:
    op: Literal["revise_item"]
    op_id: str
    item_id: str
    changes: ItemChanges           # supplied fields distinguish omitted from null
    reason: str

class RejectItem:
    op: Literal["reject_item"]
    op_id: str
    item_id: str
    evidence_ids: tuple[str, ...]
    reason: str

class RequirementPatch:
    operations: tuple[AddItem | ReviseItem | RejectItem, ...]
```

NewItemFields = semantic fields in §2, no server IDs/revisions. ItemChanges permits category/content/source/evidence/stance/verification/owner/reason axes; never ID/revision/session. RejectItem preserves content and evidence; only stance applicable and explicit human rejection. At most one mutation per existing item per turn; new adds not revised within same patch. Plan may target `add_op` locally, server resolves surviving add to item ID. No replace-all, arbitrary JSON Patch, hard delete, merge, split, formal approval. Empty patch valid.

### 4.2 Deterministic validation

Parse raw JSON envelope and action/reply where required, then validate each raw op independently via typed adapter. Reject unknown field/discriminator, invalid enum/null, empty content, unknown target, cross-session references. A provider that rejects full response without raw result is proposal failure. Duplicated op ID or multiple mutations to same existing item: reject entire conflicting group, retain other independent ops. Server assigns IDs. Each rejected op has locator and reason (`unknown_item`, `invalid_evidence`, `no_new_support`, `duplicate_item`, `invalid_status`, etc.). Apply accepted ops on immutable base copy, no intermediate repository writes. Valid op cannot depend on a failed add. If B action target refers to removed add, clear/log; C excludes action; B+R review/plan reads preview, never assumes removed item exists. No structure check proves semantic relevance. Measure rejected-op reasons and semantic errors separately.

For `invalid_status`, the optional `detail` identifies the specific domain
rule, such as `category_stance_mismatch` or `verification_evidence_mismatch`.
The broad reason stays stable for evaluation counts. Validator detail never
contains the rejected model text or evidence.

The model-facing item schema lists the category and stance dependency using
the same category and human-stance sets as the validator. Adoption and
rejection require stance evidence. Other stances leave that evidence empty.
An operating objective can be recorded while the choice of solution remains
exploratory. Neither the schema nor the validator supplies missing human
adoption evidence.

`verification_owner_label` preserves an explicitly stated person, team or
role alongside the owner category. The label is optional for older drafts,
requires an assigned owner category, and is cleared when that category
changes without a replacement label. Cite the requester message in the
item's evidence and display the label in the export when available.

### 4.3 Evidence freshness, corrections and no-op

Maintain independent historical high-water marks for human stance evidence and human verification evidence (max server sequence, initially zero; can derive from trace). Clearing active evidence does not reset history. Enter/exit ADOPTED/REJECTED or new human verification report needs relevant human evidence newer than corresponding mark or explicit human correction; new evidence for one axis does not authorize the other. Conservative invalidation of obsolete verification not a new report. Content correction can cite earlier human messages including already-cited ones; mark `correction` when no newer human content evidence, else `update`. Category/source correction requires reason, not new human evidence. No-op exact or conservative format equivalence is allowed without new evidence. Reason evidence requires actual human expression relevant to current choice; use same distinction between correcting an omitted earlier reason and adding new evidence. Adding a genuine reason can change traceable business content; repeated or paraphrased reason need not.

### 4.3.1 Current-proposition binding

For non-format content/category/source edits where old or new item has adopted/rejected stance or reported verification, require complete post-image and explicitly supplied axis status/evidence plus reason. Omitted axis fields reject operation. Genuine changed adopted proposition requires new supporting human evidence satisfying freshness; correction of faithful omitted qualifier may use old evidence if it supports the corrected proposition. If unclear, preserve adopted item and use separate proposal/open question. If external fact changed and prior verification no longer applies, set UNVERIFIED, clear active verification evidence, assign owner; preserving REPORTED_VERIFIED requires supporting evidence for new fact. For prior/new decision reason, explicitly keep with evidence only if applicable to new proposition, or clear it. Old approval/reason never silently attaches to a new choice. Validator enforces structure and evidence identity; semantic binding evaluated empirically. Do not infer confirmation from reviewer verdict or user silence.

### 4.4 Contradictions and duplicates

Explicit correction/rejection: revise stable ID, trace old. Unresolved conflict: keep prior adopted item, add evidence-backed OPEN_QUESTION or ASSUMPTION and clarify. No silent latest-wins. Provide all small-session items with IDs, relevant rejected proposals. Exact duplicates compare category + content after conservative NFC and trim; no lowercasing, punctuation/negation/number changes. Same text/different category: trace, not merge. Near-duplicates measured, not automatically embedding merged. No vector store until evidence supports need.

## 5. Commit, revision and export

Draft starts revision 0, item 1. A material commit increments draft once regardless of number of ops; affected item revision increments once. Material semantic content, provenance, adoption, verification, human decision reason or owner changes count; pure format, conversation, planning metadata and exact no-op do not. Use conservative field comparison (not LLM assertion). Commit user message, accepted patch, final reply, actual question event, turn outcome and session recommendation atomically in process. No intermediate review writes. Fatal proposal failure preserves base and input. B+R review/plan failure may commit independent validated ops with no completion; D Critic failure no-change. Export from committed snapshot with original problem, current scope/decisions, alternatives when recorded, reasons/evidence, unknowns/owners and current status. No invented acceptance criteria or verification. Readiness is not a P0a status.

## 6. Review and session-control contracts

DiscoveryReview and DiscussionAction detailed in QUESTION_PLANNER §2/§5. Minimal B+R session metadata:

```python
class SessionProgress:
    status: Literal["exploring", "awaiting_confirmation", "paused", "completed"]
    reviewed_turn_id: str | None
    reviewed_draft_revision: int | None
    stop_reason: str | None
```

Review recommendation is immutable per returned outcome and records verdict/findings, exact preview identity within turn, committed resulting revision, review error if any. No hash or generic lifecycle engine. Commit CONVERGED only if review matched committed preview and rendered recommendation. Confirmation is explicit user command bound to latest awaiting-confirmation outcome, with no semantic input; check turn ID and revision; any ordinary new message invalidates recommendation even on no-op. Stop/budget/error can pause but never create completed status. Resume/reopen clears active recommendation and loads latest state. This metadata does not advance draft revision. Human choice adoption separate from completion acknowledgement. No formal submitted versions.

C optional target metadata: stable target ID, description, item ID if any, open/answered/deferred, owner, known prerequisite IDs, evidence, repeat reason. Only C/D implementation adds it; no cross-role formal state. D optional immutable `Candidate` (patch, action, review-relevant reply, candidate ID, base revision) and `CriticResult` (candidate ID, PASS/REVISE/NEED_USER/REJECT, localized findings, rationale). Never reuse PASS on changed candidate. One repair and four total attempts; partial repair removes dependencies and revalidates/re-reviews, otherwise no-change. D is distinct from DiscoveryReview and cannot mark convergence.

## 7. Future domain concepts (moved)

See ROADMAP §1.4, §2.5, §3.3; no deferred classes or tables in P0a.

## 8. Acceptance fixtures

- Stable ID across update, earlier correction, explicit rejection; stale adoption evidence cannot carry to new proposition; verification axes independent.
- Reason absent remains unknown; AI reason not human-owned; changed decision clears/rebinds rationale; reaffirmation with no new info does not inflate revision.
- Stance-inapplicable category, cross-session evidence, duplicate op, unknown reference: reject only affected operation group. Invalid envelope: no change. No-op: no revision.
- OPEN_QUESTION resolves through same-ID change with evidence; DEFER remains open. Rejected add target cleared/excluded as specified.
- Reviewer findings cannot serve as evidence. CONVERGED not formal approval; no completion on missing/stale verdict. Same-revision new message still invalidates old recommendation. Export on pause retains unknowns.
- A sees no B state; chosen actual question only; D stale candidate review cannot pass. No claim that schema correctness proves semantic support.

## 9. Implementation guidance

First minimal model, repository, operation adapters, renderer and tests. Pilot determines item granularity, optional reason usefulness, prompts and duplicate annotation. Do not add generic dependency graph or decision ledger. Semantic fixture failures are empirical, separate from structural invariants.

## 10. Revision history

- 0.2.3: add optional human-owned reason, session progress, review binding; preserve evidence, patch and revision semantics. Reconstructed from accessible v0.2.2 text, not byte-for-byte original.
- 0.2.2: current-proposition evidence binding, separate freshness axes, operation isolation, open-question resolution.
