# AI-Guided Requirement Discovery & Negotiation Platform — Question Planner

- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `protocol` — direct B and convergence-guided B+R; C/D optional
- **Last updated:** 2026-12-11
- **Authority:** [SPEC.md](../SPEC.md) v0.4.3; [ARCHITECTURE.md](../ARCHITECTURE.md) v0.4.3; [DOMAIN_MODEL.md](../DOMAIN_MODEL.md) v0.2.3

> The next action should improve a consequential decision, help the requester form or reaffirm a preference, or answer their actual question. It need not fill a field or even be a question.

## 0. Scope

B is direct structured action baseline. B+R is the decision-guided product prototype: independent Discovery Reviewer determines if further dialogue is worthwhile, Question Planner selects and expresses the next action. C explicit filtering and D Turn Critic remain optional experiments. Model judgments do not approve facts or decisions. No learned policy or numerical VOI optimizer in P0a.

## 1. Discussion objectives and context

Read raw transcript, current user input, current committed or validated preview state, actual question history; no hidden evaluator targets. Prefer original goals over solution-first requests, discuss real impact, preserve user agency. Distinguish:

| Uncertainty | Preferred action |
|---|---|
| Existing user-known fact missing | CLARIFY if material and answerable |
| User preference not formed | EXPLORE or COMPARE, give balanced options and allow defer |
| Technical/external fact user cannot verify | DEFER with owner and impact; ask for known contact only if valuable |
| New input conflicts with adopted choice | RESOLVE_CONFLICT, do not silently overwrite |
| User explicitly asks for explanation | ANSWER; may be valuable without any patch |
| User reaffirms choice after tradeoffs | Preserve choice and actual rationale, no reward for changing it |

The purpose is to emulate experienced RD's reasoning process, not to fill a requirements form. Do not presume a proposed technical solution is feasible or that all user preferences already exist. Avoid leading options, fabricated cost estimates, pressure to adopt AI recommendation, or framing disagreement as failure. Do not repeat questions when no plausible new information exists. Discussion can change direction if the user explicitly chooses; otherwise preserve original objective.

## 2. Minimal action contract

### 2.1 Vocabulary

EXPLORE (motivation and use context), CLARIFY (material answerable uncertainty), COMPARE (alternatives and tradeoffs), RESOLVE_CONFLICT, ANSWER, SUMMARIZE, DEFER, STOP. One main question at most, not mandatory, shared across all arms including A. STOP carries no substantive follow-up. In B+R a convergence summary can invite explicit confirmation; confirmation is not a new information question. DEFER never reasks the same deferred question.

### 2.2 Logical schemas

```python
class TargetRef:
    kind: Literal["item", "add_op"]
    id: str

class DiscussionAction:
    mode: Literal["explore", "clarify", "compare", "resolve_conflict",
                  "answer", "summarize", "defer", "stop"]
    target: TargetRef | None
    question: str | None
    reply: str  # conversational only; no claims about saved state

class DirectProposal:
    patch: RequirementPatch
    action: DiscussionAction
```

B single structured proposal; B+R extract call returns patch only, planner returns DiscussionAction after review of validated preview. `question` if provided must be the actual main question in reply, not unused candidate. Server resolves add_op to surviving stable item ID; invalid target cleared in B, excluded in C; B+R planner uses only preview references. B+R invalid plan target or mismatch → safe response, no completion claim unless a valid reviewed summary is rendered. Schema cannot fully prove semantic reply consistency. Save state claims only from deterministic committed renderer. Prompt and output field ordering fixed per run.

Model-backed B and B+R require `mode` in the selected action. The trace records
that mode and the resolved item target after commit. STOP pauses the session and
carries no substantive question. A keeps its conversation-only output format.

For B's direct proposal, a whitespace-only mismatch in question metadata is
resolved to the exact wording in the visible reply. If the wording does not
match, the visible reply and independently valid patch operations are kept.
The unmatched question and its target are discarded and the trace records
`question_missing_from_reply`. B+R also accepts a whitespace-only mismatch.
For different wording it keeps strict reviewed-action validation and uses the
bounded retry. If the retry fails, it keeps the valid draft and traces the
original review separately from the inconclusive outcome. It publishes no
question or confirmation recommendation from the failed plan.

### 2.3 Direct policy

A/B use the same core thinking-partner instructions: answer explicit request first, assess consequential next step, avoid unjustified repeat, distinguish unsupported facts from adoption, allow stop/defer and non-question discussion. B additionally reads state and emits patch. No C filters or extra critic calls in B. A should be competent at stopping and decision-guided discovery without typed state; do not make A/B artificially weaker than B+R.

## 3. History and exposure

Record only final actual question via DOMAIN_MODEL §3, with message ID/turn and resolved item reference. Internal review findings and rejected alternatives only trace. Same item may have different information targets; different wording may be a repeat. C optional target IDs reflect information need, not item ID. A judged post hoc from transcript. No human-read assertion. Valid empty patch does not imply no progress: comparison, understanding or reaffirmation may produce no new item.

## 4. Explicit eligibility experiment (C; optional M3)

Start only after B traces establish nontrivial targeted error opportunities. C uses single proposal with common patch, at most 3 ordered action alternatives (each full reply), and evidence-backed target updates. Do not pool different patches. Choose first eligible in model's existing preference order; no additional weighted score. If none eligible, safe non-question action. Metadata only in C/D: server target ID, description, optional item, status open/answered/deferred, owner, known prerequisite IDs, evidence references. Candidate action includes target ID or local proposal ref, repeat reason (none/new_evidence/changed_requirement/user_reopened/previous_answer_incomplete), evidence. Validate refs, owner, state, no dependency cycles; metadata cannot change business items or increment draft revision. Unknown checks marked not_assessable, not falsely verified.

| Rule | Exclude when established |
|---|---|
| answered_target | already resolved without new basis |
| repeated_target | same target asked with no supported repeat reason |
| wrong_owner | requires RD/external fact user cannot establish |
| unmet_prerequisite | known necessary dependency unresolved |
| deferred_target | deferred without user reopening |
| invalid_reference | absent item/target/evidence |
| user_stop | explicit stop (applies all arms) |

Do not block legitimate re-asking after new evidence or changes. User may know contact/constraint without being able to verify technical fact. Semantic relevance, novelty, support, value still model/human judgments. Log each candidate outcome, exclusion reason, unknown checks and selected action; unexamined candidates mark not_evaluated. Only chosen question in history. Targeted Error Opportunity Rate = number of actual main questions with one or more targeted errors / number of actual main questions, N/A if zero. Diagnostic, not mathematical upper bound on downstream improvement. If C has no eligible question, do not invent another; use safe summary/answer/defer.

## 5. Discovery Reviewer and adaptive convergence (B+R)

### 5.1 Reviewer contract

The Reviewer independently reads validated preview and raw conversation, evaluates whether another achievable discussion action has plausible decision value. It does not score completeness, require all categories, approve formal readiness, produce a patch or rewrite user decisions. It should actively look for consequential user-resolvable uncertainties, unexplored tradeoffs, unexamined solution assumptions, contradictions and user-understanding gaps. It also asks if the user can actually contribute, whether the next step changes decisions or action, and whether benefit justifies burden. Avoid repeat or inaccessible facts. The model may identify multi-step opportunities; no numeric utility estimates.

```python
class DiscoveryFinding:
    description: str
    owner: Literal["pm", "rd", "external", "mixed", "unknown"]
    user_actionable: bool
    decision_impact: str  # concrete decision or next action affected
    evidence_ids: tuple[str, ...]
    item_ids: tuple[str, ...]
    suggested_mode: DiscussionMode | None

class DiscoveryReview:
    verdict: Literal["continue", "converged", "blocked", "inconclusive"]
    findings: tuple[DiscoveryFinding, ...]
    rationale: str
```

Server records turn/preview identity and reviewed revision, validates references and enums. Reviewer references are explanatory, not new human evidence. `user_actionable` may include understanding a tradeoff or selecting a preference, not confirming inaccessible external facts. Evidence IDs do not prove semantic support. Avoid invented owner when unknown; use UNKNOWN and explain. Findings do not become domain items automatically. If verdict CONTINUE lacks a credible user-actionable finding or explanation, treat malformed/inconclusive rather than blindly asking. BLOCKED means no safe useful progress/recommendation without essential external prerequisite. CONVERGED may include outstanding RD-owned investigations with clear handoff next step. Do not label missing external fact verified.

The model-backed path requires at least one cited conversation message for
each finding. Empty item references are valid when the finding concerns
something absent from the preview. CONTINUE requires an actionable finding.
If a planned question targets an item, the item must appear in an actionable
finding. Mark facts already supplied by the requester as non-actionable when
the gap is in the saved draft. The Planner can acknowledge the omitted fact
from the transcript and explain the next step without claiming it was saved.

The reviewer prompt asks for up to two findings that affect the next action
and a one-sentence rationale. If the provider truncates the response, the
one permitted retry asks for only the most consequential finding. Reported
token usage from an unusable response remains available for accounting.

### 5.2 Routing and stopping

| Situation | Verdict / action |
|---|---|
| Consequential answerable fact, tradeoff or useful explanation remains | CONTINUE, plan best action |
| No valuable user action remains; next owner/steps are intelligible | CONVERGED, summarize and request explicit confirmation |
| Essential prerequisite prevents meaningful progress, no useful user action | BLOCKED, explain, pause or export draft |
| Review/plan failure or insufficient reliable judgment | INCONCLUSIVE, grounded fallback, no completion |
| User explicitly pauses/stops | Honor, no forced reviewer loop; incomplete export allowed |
| Experiment cap | Budget stop with incomplete or already completed status, never infer PASS |

CONVERGED is a recommendation, not terminal human approval. Normal completion of B+R requires explicit confirmation of latest committed recommendation; user may decline/reopen; any substantive new input requires fresh review, even if patch empty. See ARCHITECTURE §3A.2. No fixed conversation length, but no guarantee convergence. If repeated attempts do not advance understanding, change explanation, compare alternatives, defer or recommend pause; never generate endless questions merely to satisfy completeness. No forced continuation after user asks to stop. A/B natural stopping remains enabled as comparison, not independent-review completion.

Before recommending convergence, distinguish the audience that can view an
in-scope resource from the actors allowed to create, change or cancel it.
Clarify the most consequential unanswered action when the answer changes
first-release behavior and the requester can decide. Treat authentication
and technical feasibility as RD checks when the requester cannot decide.
A recommendation that still contains a requester-actionable finding is invalid.

### 5.3 Planning from findings

Use highest relevant impact that is answerable or meaningfully discussable by user; not necessarily highest theoretical severity. Prefer addressing current user question; select one main issue, explain why it matters in plain terms when helpful. Present balanced alternatives, including doing nothing or maintaining existing choice. Ask specific counterfactual only where grounded, e.g. whether daily summary would support the actual meeting need, not assert it is cheaper by a fabricated amount. If no useful answer, say what RD should investigate rather than ask user to guess. For convergence, summarize initial goal, current choice and known reasons, alternatives if relevant, remaining unknowns/owners and next action. Never claim actual saved changes until renderer. If planner cannot safely produce an action consistent with review, fall back to INCONCLUSIVE; no model-model retry loop beyond attempt budget.

### 5.4 Safety and publication

Fatal proposal failure: no-change, retain user input. Valid independent operations may survive B+R review failure but review cannot pass; fallback uses grounded committed preview and clearly marks uncertainty. Do not promise a complete document. C no eligible action may still commit independent valid patch. D follows separate critic binding/repair. QuestionEvent matches actual reply. Respect user autonomy and non-leading dialogue throughout.

## 6. Turn Critic (D; optional M3)

Old Semantic Reviewer is now Turn Critic. OFF/SHADOW/ACTIVE, candidate binding, one repair and max four total calls in ARCHITECTURE §4 and DOMAIN_MODEL §6. Semantic checks: unsupported assumptions, intent drift, contradictions, inappropriate question, missing material scope. Localized findings with evidence, not one score. SHADOW evaluates original saved candidates offline, no mutation. ACTIVE repair or partial removal uses original base, new candidate, revalidation, reselection and re-review. Global failure or inseparable dependencies → no-change. Critic PASS not DiscoveryReview.CONVERGED. B+R does not depend on D or automatically stack with it.

## 7. Observable examples and prompts

Example: user asks real-time dashboard; compare immediate operational response vs daily meeting summary. Ask one question about actual action timing. Both reaffirming immediate need and choosing daily summary can be good. Unknown API frequency remains RD-owned; no additional PM guessing. If user chooses daily based on meeting schedule, retain actual rationale, not an AI-invented cost argument. If reviewer sees a valuable user-resolvable issue (who acts on alert), continue; if no issue, summarize and invite confirmation. If user stops midway, export partial result. Shared core prompt applies A/B/B+R/C/D; review prompt separate and receives no hidden answers.

## 8. Evaluation

EVALUATION defines matched opportunity, residual counts, decision evolution/ownership, question/action utility, premature convergence, over-questioning, human comprehension and RD next-step ability. Evaluate reviewer false stop/missed stop, inappropriate owner and model uncertainty using independent annotations; model CONVERGED not ground truth. Track no-op streak, repeat, stop reason descriptively; no fixed streak threshold. Compare B vs B+R separately; C/D only justified by errors. C targeted opportunity rate and D shadow/repair metrics not proxy for product success.

## 9. Research (deferred)

See ROADMAP §4.2: value of information, sequential decision, qualitative vs numerical adaptive stopping, learned policy. No fixed scalar score or entropy-only objective at P0a.

## 10. Acceptance

Mock and semantic cases: one main question or no question; compare preference and preserve original goal; resolved target not reasked without reason; wrong-owner external unknown deferred; CONVERGED summary plus confirmation, never forced completion; new input invalidates stale recommendation; user pause/export respected; reviewer timeout no PASS; non-question action valid; chosen question history only; optional C filter/D repair invariants. Repeated question and leading dialogue remain empirical errors, not schema guarantees.

## 11. Revision history

- 0.2.3: separate discovery convergence from turn critique; decision-guided action value and user confirmation; preserve B direct policy and optional C/D. Reconstructed from accessible v0.2.2 text.
- 0.2.2: first planning baseline, explicit state and stopping as action; superseded for B+R.
