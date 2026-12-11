# AI-Guided Requirement Discovery Platform — Evaluation

- **Document version:** 0.2.3
- **Design package:** v1.1.0
- **Doc status:** `protocol` — formal experiment protocol; exploratory results recorded
- **Last updated:** 2026-12-11
- **Authority:** Experiment protocol and metrics. [SPEC.md](../SPEC.md) v0.4.3 controls scope; [ARCHITECTURE.md](../ARCHITECTURE.md), [DOMAIN_MODEL.md](../DOMAIN_MODEL.md), [QUESTION_PLANNER.md](./QUESTION_PLANNER.md) define contracts.

## 1. Research questions

H1: stateful discovery reduces distinct avoidable material requester-resolvable residual questions relative to strong chat. H2: does not sacrifice intent, ownership, burden, feasibility or reliability. H3: explicit filter adds value (B vs C); H4: turn critique/repair adds value (C vs D). H7: users form or reaffirm meaningful, self-owned decisions and RD can act; H8: independent convergence review helps choose valuable next steps and avoid premature stop/over-questioning (B vs B+R). H5 P0c negotiation and H6 P1 project knowledge deferred. Engineering correctness and model PASS are not evidence of product effectiveness. Residual count remains primary quantitative measure, not a sufficient measure of senior-RD behavior.

### 1.1 Step 0: opportunity validation

Sample 15–20 actual RD clarification questions from authorized real work. Classify `pm_resolvable_upfront`, `needs_rd_knowledge`, `formed_after_output`, `unclear`; record evidence, one-annotator limitations and selection. First-class proportion estimates addressable existing follow-ups, not a bound on preference formation or total cost. Also note examples where one valuable discussion changed or reaffirmed direction. If data unavailable mark blocked, no fabricated base rate. Use only authorized environment; real work data development-only, not public corpus. Low addressable proportion prompts reconsideration, not automatic architecture expansion.

#### Step 0 intake

Before reading outcomes, record the approved source, date range, inclusion and
exclusion criteria, sampling order, permitted storage and reviewer. In the
approved location, record one row per sampled question:

| Sample ID | Approved source reference | De-identified question | Context available before RD review | Category | Evidence and rationale | Decision changed or reaffirmed |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

Use `pm_resolvable_upfront` when the requester could reasonably answer before
RD review, `needs_rd_knowledge` when the answer depends on RD investigation,
and `formed_after_output` when reviewing an output first created the question
or preference. Use `unclear` when evidence does not distinguish these cases.
Report counts for all four categories, the eligible denominator, exclusions,
and annotator limitations. Keep any real-work rows out of Git.

For the current prototype, the user approved a review of public maintainer
clarifications and a separate blind AI reviewer for A/A calibration. Record
those results as proxy evidence. The public sample supports rubric and
opportunity exploration within the sampled threads. Human calibration and
the authorized target-workflow sample will be collected at the human testing
stage. See the [M0 handoff](./PILOT_CASES.md#m0-handoff).

## 2. Arms and order

| Arm | Configuration | Purpose |
|---|---|---|
| A | Full conversation, competent discovery prompt | Strong ordinary chat baseline |
| B | A core + typed state, patch validation, direct action | State package comparison |
| B+R | B domain + separate extract/review/plan calls, convergence routing | Product prototype; B vs B+R tests review/separation/compute package |
| C (optional) | B + ordered alternatives and explicit eligibility filter | B vs C only if targeted errors occur |
| D (optional) | C + active Turn Critic and bounded repair | C vs D only if shadow evidence |
| A+N (optional) | A plus visible free-text notes carried into next turn | If B improves, exploratory state vs typed-state ablation |

B+R does not include C or D by default. Old v0.1.1 arm names not interchangeable. Use shared core prompt, model family/version, task info, max interaction opportunity and one-main-question rule. A and B may naturally ask, compare, stop, defer, summarize and invite user confirmation; do not deliberately make them weak. No B+R-only hidden truths or evaluator labels. Freeze arm-specific prompts and settings, record extra compute. A+N only exploratory, separate from main outcomes.

Order: Step 0 → freeze pilot protocol/cases → A/A → paired A/B and B+R (same frozen scenarios, can execute A/B first) → early real-user pilot → error analysis/decision. C only after nontrivial B target errors; D only after SHADOW evidence. Choose one held-out primary comparison before held-out access. No automatic phase advancement or stacking optional arms.

### 2.1 Strong shared baseline instruction (starting point, not frozen)

> Help the requester discover what they actually need before asking engineers to build it. Clarify goals and context, compare balanced alternatives when preferences are unformed, ask consequential answerable questions only (at most one main question per turn), answer the user's actual question, preserve their choices, distinguish facts, proposals and decisions. When another user-actionable discussion step is unlikely to improve a decision, summarize knowns, unknowns and next owners; invite confirmation. Respect stop or defer. Never invent commitments or technical facts.

### 2.2 Comparison regimes

Primary matched visible interaction opportunity: same max user replies, finalization opportunity, question rule, task info. Count actual delivered question units; report residuals by cumulative question units as sensitivity if secondary questions create imbalance. No forced padding; early stop allowed. Secondary total-resource matched analysis with fixed provider-specific tokens/cost/call/time caps; cap binding and incomplete outcomes reported. B+R adds compute and decomposition, so do not infer independent reviewer causality alone. B+R uses 3 ordinary calls, max 4 attempts; B/C 1 ordinary call with bounded fallback; D max 4 attempts. Actual model budgets per architecture. Pilot thresholds predeclared; report cost, latency and failures.

## 3. Dataset design

8–12 paired pilot cases suggested (4–6 synthetic, 4–6 external feature requests), not powered sample. Include at least three state-stress scenarios (long 15–20 reply, change/conflict, long multi-info message), solution-first request, unformed preference, no useful next question, external-owner unknown, leading-question risk, user stop. Select before seeing outputs. GitHub feature requesters often engineers, unlike target novice users; note validity limits.

External cases: predefine repos, dates, inclusion/exclusion, sampling order, licenses; freeze initial issue, author roles, timestamps and source URL. Exclude sensitive/irreconstructible cases. Separate initial request, known facts with disclosure conditions, external unknowns, preferences formed later, maintainer questions and outcome; later solution not predetermined truth. Alternative good answers valid. Hide reference targets from evaluated system; no original issue web access. Report corpus memorization risk. Real-work examples consented and development-only.

### 3.1 Manifest (logical fixture, not production schema)

```yaml
scenario_id: synthetic-01
source_type: synthetic
source_url: null
source_snapshot_date: null
split: pilot
initial_request: <same visible request>
known_facts: [{id: fact-01, content: <fact>, disclosure_condition: <when relevant>}]
external_unknowns: [{id: ext-01, owner: RD, content: <investigation>}]
preference_state: [{id: pref-01, initial: unformed, response_policy: <bounded alternatives, no forced choice>}]
material_targets: [{id: target-01, importance: material, pm_resolvable: true, resolution_evidence: <criterion>, source_refs: []}]
constraints: []
stop_policy: <frozen identifier>
```

Independent annotation where feasible. Keep rubric labels separate from simulator persona/knowledge. Split by issue/thread and ideally repo/feature family; related cases never cross. Freeze manifest/hash and held-out split before selection (experiment metadata, not runtime digest). If held-out informs tuning retire it and obtain new test set. Document exclusions and changes.

## 4. Simulation and real interaction

Simulator uses fresh context per arm, same known facts and preference policy, no arm label or scores; preferably separate model family from evaluated system/judge. Randomized run order and recorded seed (not guaranteed deterministic). Answer actual questions naturally, disclose relevant known facts, don't invent external facts, permit legitimate choices or unchanged preference, don't force historic resolution. Keep consistency; note simulator deviations, no quiet run replacement. Prespecify max user replies (starting proposal 8, state-stress up to 20, plus common finalization instruction); caps are experimental only. Record stop cause assistant/user/confirmed convergence/blocked/budget/failure. At budget ask final grounded brief, no new facts. Do not mark budget stop completed unless already confirmed. If fixture invalid under arm-independent rule exclude entire pair and report.

### 4.1 A/A noise check

Run A twice for every pilot scenario with independent simulator contexts and full judging. Define e_i=q(i,A1)-q(i,A2), N paired cases; report mean/spread, MAE=N^-1 sum |e_i|, RMSE=sqrt(N^-1 sum e_i^2), win/tie/loss. MAE/RMSE are scenario scale, not aggregate thresholds. Prespecify scenario-level paired resampling of mean e_i or independent replicate diagnostics for aggregate variability; small N unstable. Freeze meaningful threshold above aggregate noise and based on practical value before A/B. If noise comparable to effect, improve judge/add replicates. A/A is diagnostic, not a calibrated null for B.

### 4.2 Early real-user pilot (required P0a; exploratory)

Recruit approximately 3–5 consenting target requesters unfamiliar with prompting (planning suggestion, not power calculation), plus independent RD reviewers. Use real tasks the participants own and are authorized to disclose; allow non-sensitive substitutes. Do not teach prompting, checklist fields or desired answers; brief only how to interact/stop/export. Record initial request in their own words before session; optional neutral pre-interview about existing goals/constraints without disclosing evaluator labels. Run B+R in the pilot browser interface. If a comparable interface is available for both arms, optionally counterbalance A/B+R across distinct matched tasks and participants to limit learning. The small qualitative sample supports usability observations. If no comparison, label usability study. Do not transfer unauthorized employer data. Obtain consent for transcripts, redact identifiers, allow withdrawal; record exclusions and missing answers.

Observe where user gets stuck, misunderstands, corrects, rejects suggestion, changes/reaffirms choice, stops or exports. Collect time, turns, question burden, perceived usefulness, willingness to send draft, reasons for refusal and unprompted feedback. No coaching before teach-back. After session, ask neutrally, without AI draft in view initially: (1) originally what were you trying to achieve? (2) what did you decide to do first? (3) why, and what is still undecided? Accept legitimate no-decision with reason, distinguish user ownership from parroting generated wording. Independent RD gets common normalized brief blind to arm; asks what they would do next, what decision remains, what requires verification and who should own it. Compare with transcript and user account, not solely evaluator expectation. Optional separate native brief review. Record direct evidence and failures. The product-level pilot must collect both sides' ability to explain; no claim of success if only residual count decreases. P0b extends real testing and interaction UI, not first human contact.

## 5. Judging, blinding and output

Primary judge reads anonymized visible transcript + frozen reference targets, no internal state, reviewer findings, arm identity or trace. Each target resolved_at_message_id indicates final sustained supported resolution; revoked resolution only counts when re-resolved. Normalize same transcripts with frozen model/prompt/template/limit to common brief for blind RD secondary judging; no hidden facts, state or labels. Preserve original goals, current scope, adopted/proposed choices, human reasons, unknowns and owner; cite transcript internally; missing explicit unknown. Native output secondary separately (not necessarily blind). Exclude native briefs generated solely for secondary from normalizer consistently; include ordinary delivered summaries. Audit normalizer on prespecified sample/all severe suspected errors, omissions/additions/status distortion per arm; identical retry policy; report failures/sensitivity. Never manually improve only one arm. Remove identifying style labels without changing meaning; optional judge arm guess, record rate.

## 6. Primary metric: residual clarification count

Count distinct materially consequential uncertainty or false resolution when requester could reasonably clarify during exploration (including reasonable preference formation) and no supported adequate resolution exists. Pending label/omission/unsupported claim not resolution. Technical external owner investigations separately counted; scope changes legitimate only if informed and human-adopted. No reward for silently removing original scope or hallucination. Adjudicate novel targets blind, apply consistently across arms, log amendments and sensitivity against frozen reference-only targets.

### 6.1 Annotation

For each target: ID, material yes/no, owner PM/RD/external/mixed/unknown, PM-resolvable yes/no/uncertain and rationale, resolution supported/unresolved/unsupported/legitimately_out_of_scope, resolved_at_message_id or null, evidence IDs, blocking/material_nonblocking/minor. Deduplicate by decision-relevant uncertainty, not surface text. Split independent implications, distinguish unknown owner from confirmed PM-resolvable. Judges may discover new targets; adjudicate blind and preserve frozen analysis.

For a supported target, use the first message that makes the resolution
sufficient after its last reopening. A later assistant summary that repeats
the same evidence does not move that position.

### 6.2 Estimand

Let N be paired scenarios, q(i,g) residual count for scenario i, arm g; Q_g=N^-1 sum_i q(i,g); d_i=q(i,A)-q(i,g); Delta_g=N^-1 sum_i d_i. Positive Delta means fewer residuals. Report raw paired counts, mean/median difference, win/tie/loss, distribution and uncertainty; relative improvement Delta_g/Q_A only Q_A>0. B vs B+R, B vs C, C vs D use corresponding predecessor. Average repeated runs within scenario/arm or scenario-clustered analysis, not independent pseudo-samples. Report repo clustering sensitivity. Pilot descriptive, no significance claim. Held-out preregister paired scenario bootstrap (e.g. 10,000 draws, fixed seed, percentile 95% CI); consider paired sign/permutation only if justified, predefine multiplicity or label exploratory. Sample size follows pilot variance, practical effect, clustering and failures.

Sustained-resolution curve r(i,g,k) counts targets not finally resolved by k-th requester reply; carry endpoint forward after early stop and mark stopped. Retrospective, not exact online uncertainty: reopened early issue counts only at final supported resolution. Active-only curves descriptive selection-biased. Report all assigned runs, by visible replies and question units if needed.

### 6.3 Failure and missing data

Retain every assigned run. Judge transcript up to failure; missing evaluable transcript → all applicable reference targets unresolved plus catastrophic-failure indicator, completion rate; novel-target penalty sensitivity with common adjudicated set. Report complete-case only secondary, plausible best/worst-case sensitivity. Remove whole pair only for predeclared arm-independent invalid fixture, disclose. No silent timeout exclusion.

## 7. Secondary measures and guardrails

| Measure | Operationalization |
|---|---|
| Intent preservation / scope | Original objectives and legitimate evolution supported; unsupported scope additions/deletions flagged |
| Unsupported assumptions | Count facts, commitments or rationales presented without support; severity/evidence |
| Duplicate items | Duplicate semantic items / all effective items, typed arms only; N/A zero denominator |
| Repeated/irrelevant questions | Actual delivered main questions with unjustified repeat, irrelevant or wrong-owner; counts and rate |
| Decision evolution | Annotate formed, revised, narrowed, expanded, rejected, reaffirmed, deferred, no change; link before/after messages, triggering action and user evidence |
| Decision ownership | Human explicitly owns choice/reason vs tentative, unclear or AI-led/pressured; audit actual words; no reward for number of changes |
| Action utility | Prospective plausible consequential benefit/answerability and retrospective observed decision or understanding contribution; label unknown separately; non-question actions eligible |
| Premature convergence | At recommendation time, independently identified actionable consequential remaining step, with evidence; count/rate among recommendations |
| Over-questioning | Continued questioning where no valuable user action remains, or repeated without justification; count/rate among delivered questions |
| User comprehension | Independent teach-back: original goal, current choice, reason and unknowns; assess each as clear / partial / absent / contradicted, quote evidence |
| RD actionability | Blind RD identifies concrete next action, relevant scope, owner/unknowns without unsupported assumptions; clear / partial / absent / contradicted |
| Human effort | Actual time, question units, corrections, perceived cognitive burden and willingness to handoff in real pilot; simulated turn cost only proxy |
| Reliability | Completion vs pause/failure, invalid operations by reason, corrections and no-op; no skipped failures |
| Resource | Calls including retries, input/output tokens, cost and latency per turn/case, P50/P95 descriptive |

For event-level utility, annotate `turn_id`, mode, decision affected, materiality, answerability/participation, evidence, outcome (formed/revised/reaffirmed/understood/deferred/no_observed_benefit/unknown), ownership and harm. A user explicitly maintaining a justified choice is success evidence, not failure; high change count can indicate steering. No score for merely having a longer document. Annotators inspect earlier/later context, distinguish retrospective observed outcomes from counterfactual guesses. Cannot prove causal value of an isolated question by annotation alone. For human teach-back, report individual cases and mismatches, no composite average hiding failure; user can legitimately say undecided if they explain why and next step. RD ability to act means investigate or implement appropriate next step, not necessarily start coding. Neither model review verdict nor count of filled fields is ground truth.

### 7.1 C diagnostics

Targeted error opportunity rate (# B main questions with ≥1 targeted error)/(# B main questions), N/A zero. Diagnostic not bound on end-to-end effect. For C log eligible counts, exclusions by reason, false exclusion/missed block, selected vs alternatives and cost. Only actual question affects exposure metrics.

### 7.2 B+R and D diagnostics

B+R: independently label review CONTINUE/CONVERGED/BLOCKED/INCONCLUSIVE vs actionable next step, actual chosen action, false stop, missed stop, inappropriate external requirement, planner/reviewer mismatch, user decline and resume, attempts and failure. Inspect case where reviewer recommends closure but user cannot explain choice or RD cannot act. Separate user-requested stops and budget stops; never count as model PASS. D: SHADOW true issue, false block/miss, localized evidence, repair gain and regression; offline findings cannot alter original. ACTIVE costs and bounded repair failures; compare C vs D only. Do not combine with B+R effectiveness estimates.

## 8. Judge and human calibration

Use independent judge model where practical, random blind presentation; frozen rubric with evidence citations, adjudication for ambiguous and novel targets. On development cases compare judge with human RD annotation, disagreement, severity and status errors; report agreement (raw and suitable categorical measure if sample supports) and calibration limitations. No use of held-out to tune. Held-out requires independent human RD verification, not LLM self-evaluation. Human product test includes separate requester account; model judge cannot infer private preferences as ground truth. For sensitive data use authorized environment only. Calibrate question utility/ownership definitions on development fixtures and real pilot before held-out. Log reviewer disagreement, do not replace contrary evidence with majority score without rationale.

#### Independent RD scoring record

Give the reviewer a shuffled packet with anonymous transcript IDs, visible
messages and reference targets. Keep arm, run order, simulator persona, model
judgments, traces and the ID mapping with the evaluation operator. Collect one
row per target before showing the model scores:

| Transcript ID | Target ID | Material? | Owner | Requester-resolvable? | Resolution | Final resolution message ID | Evidence IDs | Severity | Rationale |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | |

After receipt, join by transcript ID and target ID. Record agreement and any
disagreement about ownership, materiality, resolution and severity. Record the
adjudicated result and its evidence separately from the original ratings.
Freeze the rubric after development calibration and before reading held-out
outputs. Record the final A/A threshold decision in §10.1.

#### Synthetic AI calibration result

A separate AI reviewer scored six anonymized A/A development transcripts
without access to the original scores or run mapping. Resolution status agreed
on all ten reference targets. Both marked the intended audience for one trial
report unresolved because naming its operator did not establish who could use
the report. For the nine supported targets, the model judge cited the first
sufficient requester message, while the separate reviewer cited the later
assistant summary. The rule in §6.1 now explicitly anchors the resolution
position to the original evidence after any reopening. These comparisons
measure agreement on one synthetic development set. Independent human RD
verification for held-out evaluation remains open.

The subsequent ten-case A/A candidate run received a second AI blind review.
The returned summary says 40 targets, but its table covers all 46 expected
conversation-target rows. The two judges agreed on resolution for 44 of 46.
Both disagreements concern the missing queue-reduction objective in S02:
the original judge marked it unsupported and the second marked it unresolved.
The visible transcript does not claim the objective was established, so
unresolved is the better label. Both labels count as a residual clarification.
Per-session residual counts and the paired MAE of 0.30 remained the same.
For 10 of 41 jointly supported rows, the judges chose different resolution
positions. One optional citation in the second review referred to a
nonexistent message, while its cited requester message directly supported the
finding. Keep resolution-position adjudication separate from endpoint counts.
The run also had 13 simulator invalid-confirmation stops, so its A/A result
does not establish the formal pilot threshold.

After separating conversational acceptance from explicit draft confirmation,
the same ten candidates were rerun at the 8/18 reply caps under the remaining
shared US$1 budget. All 20 assigned sessions yielded scores and normalized
briefs. Nineteen stopped at the requester's choice, and one ran into a repeated
question/reply mismatch. No invalid-confirmation stops occurred. The paired
MAE was 0.40, with six ties. S01 generated one and two requester replies,
so the planned long-history stress condition remains unverified. The rerun
reserved US$0.05856 at conservative rates. The two full batches together
reserved US$0.12603. Retain the failed session and its prefix in the results.

An external AI blind review of the rerun covered all 46 assigned target rows.
Resolution status agreed on 41 rows. Four jointly supported rows had different
resolution positions, and the blind review citations all refer to messages
present in the packet. Scoring with the external review gives paired MAE 0.30
instead of 0.40 with the initial judge.

The five status differences have distinct causes. S04 combines operating need
with the consequence of equipment failure. S01 combines the original goal
with the adopted first-release boundary. E04 permits an explicit decision
criterion, so invocation of existing named commands without rewriting can
satisfy it without excluding external runners. The two S03 rows disagree
about the missing start of the one-business-day SLA. That is a useful
acceptance clarification, but the candidate target lists owner, duration,
receipt and quote constraints without specifying the start event as a
separate criterion. Keep it as a reported observation for this run.
For the next protocol revision, annotate compound targets with explicit
sufficiency criteria and decide which separate gaps count before scoring.
Preserve both original rating sets. This external AI review is a sensitivity
check and does not stand in for the independent RD adjudication.

The user accepted all nine adjudication proposals. The adjudicated ratings
are a separate record. Per-case A1 minus A2 residual differences were zero
in seven cases, +1 in one, and −1 in two. The mean difference was −0.10,
paired MAE 0.30, with a descriptive paired bootstrap interval of [−0.40,
0.20] for the mean. The A runs averaged 0.55 residuals per case across the
two replicates. Keep the practical threshold open while the long-history
condition and low baseline residual rate are checked.

In a separate long-history engineering probe, two A sessions received the
same 15 scripted requester replies and a final summary request. The requester
narrowed a two-site goal to a North-only first release midway through the
sequence. Both final summaries retained the original goal, current scope,
and the unverified RD integration check. Both prevented pending cancellations
from freeing a room. One summary omitted the coordinator's authority to
decide whether to release a room after confirmation. The AI summary grader
passed that combined criterion anyway, so record the omission separately.
One earlier response failed question-text validation twice. The scripted
probe continued to preserve the intended history length. It is a controlled
recall and summary check, separate from adaptive A/A and formal thresholds.

A subsequent B/B+R replay used the same scripted history. Both final summaries
passed the five checks after cancellation timing and release authority were
scored separately. Both drafts preserved the North-only first release and
the RD-owned, unverified sync check. B+R also kept the superseded two-site
release as a rejected item. B made 24 provider attempts and recorded 12
questions. B+R made 52 attempts and recorded 15 questions. Each had one
failed turn and continued under the script. The failures were a question/reply
mismatch in B, and an unknown item reference followed by an output-limit
failure in B+R. The replay illustrates state preservation under a fixed
history. It does not estimate live discussion burden or a multi-case
treatment effect.

## 9. Performance and reproducibility

Manifest: case/split/run/arm, model exact version/provider, prompt and schema revisions, seed/settings, attempt/time limits, visible cap, simulator/judge/normalizer versions, raw transcript and anonymized mapping, accepted/rejected ops, before/after states or reconstructable trace, findings, action, stop reason, token/call/time and failures. Store locally with access controls/redaction. No claims of exact deterministic inference. Report TTFT only meaningful user-visible text, no artificial progress; small-sample P95 descriptive. Do not expose traces or labels to other arms.

## 10. Decision protocol

### Engineering observation from the targeted B/B+R check

On three synthetic single-turn cases with the same deployed model across
arms, the model judge preferred B's visible reply in all three. B made three
provider calls and B+R made nine. B+R recorded a structured confirmation
recommendation and saved finer-grained items in the settled repair case.
In the external-access case, both arms lost an operation to validation.
B+R saw that the report goal was absent from the preview even though the
transcript stated it, and asked the requester to confirm that goal again.
Keep this as an M1.3 engineering follow-up. A missing draft entry backed
by the transcript is a recording problem. Ask another question only when
the conversation lacks consequential information the requester can supply.
The check does not establish a multi-turn treatment effect or select a
formal pilot winner.

### 10.1 Preregister

Before pilot freeze scenario selection, arms, primary quantitative comparison A vs B, planned B vs B+R and A vs B+R product comparisons, visible caps, resource regime, rubric, A/A-based practical effect threshold, guardrail tolerance (unsupported commitments, lost intent, pressure/ownership, cost/burden, failure), judge calibration and missing-data policy. No numerical cutoff invented here. Before held-out select one main comparison on pilot only, freeze threshold/sample size and metrics; additional tests exploratory unless prespecified. Qualitative real-pilot evidence is required for product interpretation but not powered statistical test. Define what counts as clear/partial teach-back and RD actionability, how disagreement is handled and minimum acceptable product evidence before review; do not retrofit criterion to outcomes.

### 10.2 Phase decision

GO to consider P0b only if worthwhile quantitative or predeclared decision-quality improvement signal consistent with H1/H7/H8, adequate user/RD explanation evidence, no material guardrail deterioration and feasible cost; document residual trade-offs and limitations. A/B tie alone does not prove senior-RD value; B+R must be separately examined. Under current H1-first protocol residual tie with only native export improvement is ITERATE, not automatic GO; separate artifact-centric validation requires approval. If residual tie but convincing decision-formation evidence, label ITERATE and preregister a confirmatory H7-centered study before phase expansion; no post-hoc endpoint replacement. ITERATE for remediable failure modes, uncertain effects or actionable qualitative findings; INCONCLUSIVE for noise/calibration/data/consent insufficiency; NO-GO for persistent inferior quality, harm or unacceptable cost. Report negative cases and alternative explanations. Product prototype delivery does not imply hypotheses established. No automatic C/D/P0b/P0c. If Step 0/human pilot blocked disclose and do not claim product validation.

### 10.3 Future evaluations

ROADMAP §1–3: P0b broader real interaction and held-out; P0c versioned negotiation/actual rework and role gate costs; P1 project-scoped knowledge experiment (control information access, resource, successive tasks). Not current P0a requirements.

## 11. Deliverable report

Include design/config manifest, Step 0 opportunities, A/A variability, paired raw metrics, residual curves, decision/action annotations, user teach-back and RD next-action cases, harm/guardrails, cost, failures and calibration/normalization audit, conclusions and explicit phase decision. Mark missing data. Keep test labels separate. Functional tests separate from product hypotheses.

## 12. Revision history

- 0.2.3: keep primary residual count, add B+R comparisons, decision evolution/ownership and action utility, convergence quality, early real-user and blind RD teach-back. Reconstructed from accessible v0.2.2 text; re-freeze rubric and thresholds before running.
- 0.2.2: A/A aggregate vs scenario noise, retrospective sustained-resolution curves, targeted opportunities diagnostic, project Wiki deferred.
