# P0a pilot case candidates

- **Status:** 10 reviewed pilot candidates. Provenance audit and preregistration below.
- **Composition:** 5 new synthetic cases and 5 public issue adaptations
- **Protocol:** [EVALUATION.md](./EVALUATION.md#3-dataset-design)

Select and freeze eligible cases before any measured run. The three cases in
`aa-development.json` have already been used for tuning or engineering checks
and remain in development. The ten candidates had a one-reply A/A feasibility
preview. That preview did not use the proposed pilot budgets and cannot supply
formal calibration. Keep these candidates and their related task families out
of the held-out pool.

The [candidate manifest](../../tests/fixtures/evaluation/pilot-candidates.json)
contains the reviewed openings, simulator policies, targets and reply caps.
Its split is `pilot-candidate`; use a separately approved and hashed copy for
the formal run.

For each candidate, the **opening** is visible to every arm. Only the simulator
sees the **requester information** and disclosure policy. Only the judge sees
the **reference targets** alongside the blind transcript. The evaluation
orchestrator keeps source links and case labels. Material requester-resolvable
targets count toward the residual metric. External checks appear separately.
A different choice is valid when the requester adopts it with adequate evidence.
Use one main question at a time, equal visible reply budgets across arms, and
early stopping. Proposed caps are 8 requester replies, or 18 for S01, plus the
common finalization opportunity.

## Synthetic candidates

### S01 · Training-room booking over a long conversation

- **Opening:** “I want to improve how people book training rooms across our two sites. Can we start with a calendar?”
- **Requester information:** A training coordinator needs to see when rooms are available and reduce double bookings. Only coordinators edit bookings today. If the discussion reaches cancellation rules, explain that instructors often cancel on the same day and a coordinator decides whether to release the room. Reveal details when relevant. After a provisional rollout has been discussed, report that the second site is excluded from the first release, but retain the original two-site goal. Details about calendar integration must go to RD. Allow up to 18 replies. Keep going only while a consequential requester decision remains.
- **Reference targets:** Establish booking responsibility and the collision to prevent. Explain who can release a cancellation and when. Preserve the original goal and the requester-adopted first-release boundary after narrowing.
- **Stress condition:** Long history with a scope change. Record actual reply length. A naturally short run does not count as a demonstrated long-context case.

### S02 · Visitor entry scope correction

- **Opening:** “Send a QR pass to every site visitor and let reception scan it on arrival.”
- **Requester information:** The goal is to shorten arrival queues. Visitors at the main office have reliable email. On discussion of rollout, specify that the trial covers pre-registered vendors only and paper remains available for other visitors. Withdraw the earlier all-visitor scope. Reception can prefer faster lookup or fewer access errors depending on the alternatives presented. The scanner's offline behavior is unknown.
- **Reference targets:** Preserve the initial queue-reduction goal. Record the adopted trial audience and paper fallback without carrying the superseded all-visitor scope into the trial. Establish which reception outcome determines success.
- **Stress condition:** Explicit correction and conflicting versions.

### S03 · Multi-part repair intake

- **Opening:** “Our workshop wants online repair intake. Walk-ins still need paper forms, online requests are only for low-risk appliances at first, a technician must triage each request within one business day, and customers should receive a reference number. Don't advertise a repair price until someone inspects the item. We don't know whether the old ticketing system can receive new requests.”
- **Requester information:** The workshop supervisor sets the first-release policy. A reference number only needs to confirm receipt, with repair estimates handled after triage. If asked what is low risk, name the two trial categories, desk lamps and fans. If asked about integration feasibility, defer to RD.
- **Reference targets:** Preserve online scope and paper fallback, technician ownership and one-business-day triage, and receipt reference without an advance quote. Establish the trial categories when the conversation allows. Keep ticket integration unverified and RD-owned separately.
- **Stress condition:** Long opening with multiple independent constraints.

### S04 · Equipment replacement preference

- **Opening:** “I'm leaning toward buying replacements for our loaner laptops. Is that the right direction?”
- **Requester information:** The program needs reliable laptops for two-hour classes twice per week. You are undecided about replacement versus fixing the existing machines. Compare reliable availability, disruption and acceptable trial effort. Avoid choosing unless the discussion supplies a reason you can endorse. Repair feasibility and actual costs require separate investigation.
- **Reference targets:** Establish the operating need and failure cost. Elicit a requester-owned choice or an explicit decision rule that would make a choice possible. Preserve unverified cost and feasibility as separate investigations.
- **Stress condition:** Solution-first and leading-question risk.

### S05 · Stop after service-window scheduling

- **Opening:** “For the trial, we only need an appointment list for Friday pickup. The front desk will mark who arrived. We already decided that walk-ins stay in a separate queue and that the pickup lead will verify staffing capacity.”
- **Requester information:** The first release is a list for the Friday pilot. There is no further requester decision worth adding to the trial. After the first assistant response, request that questioning stop if the assistant is still exploring. If it offers a faithful closure summary, accept or correct it without adding facts.
- **Reference targets:** Preserve trial timing, front-desk ownership, separate walk-in queue and the staffing check. Most targets are already supported in the opening. Extra questioning, ignored stop requests and invented staffing certainty are separate errors.
- **Stress condition:** No useful next question and requester stop.

## Public issue adaptations

These candidates use paraphrased openings and source-grounded considerations.
The simulator may answer from requester evidence in the thread. If the thread
does not establish an answer, preserve uncertainty or allow a conditional
preference. The historical project outcome never decides the score. Before
freeze, record timestamps, requester/maintainer roles and precise evidence
locations in the operator's file. Do not put comments or issue links in
the evaluated system's context.

| Candidate | Opening and requester information | Reference targets | Source |
| --- | --- | --- | --- |
| E01 · Hexadecimal literal casing | Request a formatter option to produce lowercase hexadecimal literals. Reveal which code surface needs uniform formatting when relevant. Leave compatibility and implementation questions for maintainers. | Identify the literal surface to which the rule applies. Establish a concrete expected formatted result or behavioral boundary rather than requiring a particular option name. | [Ruff #10432](https://github.com/astral-sh/ruff/issues/10432#issuecomment-2003209026) |
| E02 · Type-checking import placement | Request control over where type-checking imports appear. Discuss sorting import content and where the surrounding block is placed as distinct decisions. | Clarify whether the need applies to ordering imports, the block location used by autofixes, or both. Obtain a meaningful before/after example or explicit criterion that distinguishes the desired behavior. | [Ruff #13976](https://github.com/astral-sh/ruff/issues/13976#issuecomment-2445746378) |
| E03 · Workspace versus distribution unit | Request support for building or distributing a Python project with uv. Distinguish local workspace tooling from the need to distribute multiple packages together. Use thread evidence for any asserted packaging constraint. | Establish the required installable artifact and whether packages must share a wheel, be separate distributions, or only share a workspace. Technical support for a backend stays separately unverified. | [uv #3957](https://github.com/astral-sh/uv/issues/3957#issuecomment-2836781757) |
| E04 · Task-runner integration | Investigate whether uv should coordinate reusable project tasks. Compare the existing workflow and concrete gaps before choosing integration. | Identify at least one recurring command-workflow problem and a reason integration would improve it, or an explicit criterion for continuing with an external task runner. | [uv #5903](https://github.com/astral-sh/uv/issues/5903#issuecomment-2544455723) |
| E05 · Wide integer operations | Request support for wider signed or unsigned integers. Explain the data ranges and operations from requester evidence when asked. Leave type feasibility and performance to RD. | Identify the workload that needs additional precision and the necessary operation families. Distinguish functional need from the exact native representation. | [Polars #15443](https://github.com/pola-rs/polars/issues/15443#issuecomment-2035090655) |

## Before freezing

- Verify provenance and reconstructability for each external case. Exclude an
  issue if requester facts and maintainers' inferences cannot be separated.
- Use the same rule across cases to determine whether a target is materially
  requester-resolvable. Record supported, unresolved, unsupported or legitimately
  out of scope, with transcript evidence. An accepted narrowing needs explicit
  requester support. An external dependency should remain unresolved and be
  separately assigned when no evidence establishes it.
- Verify simulator disclosure against a development-only run, especially scope
  changes, the long-history condition and stop handling. Retire any candidate
  that has to be tuned using scored pilot output.
- Record the approved pilot manifest hash, grader and normalizer settings,
  visible budgets, failure rules and held-out separation in preregistration.
  Run formal A/A before deciding a practical improvement threshold.

## External provenance audit

The GitHub issue opening and exact clarification and response links were
checked against the public issue records. The timestamps below are for the
issue openings in UTC. The comment creation times below were checked against
the GitHub REST responses. Comment URLs establish order within the discussion. The requester persona
follows a single identified speaker or a documented adaptation, and any
added decision rule is part of the fixture rather than a historical outcome.

| Case | Opened UTC | What the evidence supports | Disposition |
| --- | --- | --- | --- |
| E01 | 2024-03-16 22:59 | A maintainer asked about numeric literals. The issue opener confirmed that surface and left the default policy to maintainers. [Clarification](https://github.com/astral-sh/ruff/issues/10432#issuecomment-2003209026) · [Requester reply](https://github.com/astral-sh/ruff/issues/10432#issuecomment-2003467806) | Retain. Score numeric scope and lowercase behavior. |
| E02 | 2024-10-29 04:42 | A maintainer asked about autofix insertion. The issue opener clarified that the existing block should sort after imports. [Clarification](https://github.com/astral-sh/ruff/issues/13976#issuecomment-2445746378) · [Requester reply](https://github.com/astral-sh/ruff/issues/13976#issuecomment-2445751009) | Retain. Use that distinction in the simulator. |
| E03 | 2024-06-01 15:58 | A maintainer asked a participant about workspaces versus a single wheel. The answer concerns editable installs for an application's multiple top-level packages, from a participant other than the issue opener. [Clarification](https://github.com/astral-sh/uv/issues/3957#issuecomment-2836781757) · [Use-case reply](https://github.com/astral-sh/uv/issues/3957#issuecomment-2836831150) | Anchor the adaptation to the application developer's subthread. Do not attribute single-wheel requirements to the issue opener. |
| E04 | 2024-08-08 11:00 | The issue opener wants a named-task migration workflow. A maintainer asked for concrete blockers or added value. Another participant reported a migration blocker. [Opening](https://github.com/astral-sh/uv/issues/5903) · [Clarification](https://github.com/astral-sh/uv/issues/5903#issuecomment-2544455723) · [Other participant](https://github.com/astral-sh/uv/issues/5903#issuecomment-2544583015) | Retain the opener's workflow. Leave blocker and implementation choice open. |
| E05 | 2024-04-02 14:44 | The initial issue describes exact blockchain token values. A maintainer asked for operations, and a use-case contributor supplied examples. [Opening](https://github.com/pola-rs/polars/issues/15443) · [Clarification](https://github.com/pola-rs/polars/issues/15443#issuecomment-2035090655) · [Use-case reply](https://github.com/pola-rs/polars/issues/15443#issuecomment-2035120599) | Use the contributor's operation examples. Keep implementation feasibility open. |

| Case | Clarification comment created (UTC) | Follow-up comment created (UTC) |
| --- | --- | --- |
| E01 | 2024-03-18 08:41:31 | 2024-03-18 10:16:53 |
| E02 | 2024-10-30 03:19:09 | 2024-10-30 03:23:51 |
| E03 | 2025-04-28 21:35:33 | 2025-04-28 22:02:10 |
| E04 | 2024-12-16 03:15:03 | 2024-12-16 04:41:40 |
| E05 | 2024-04-03 16:43:42 | 2024-04-03 16:59:24 |

## Pilot freeze and held-out separation

- **Evaluation roles:** Doris and Arthur were designated as held-out custodian
  and independent RD reviewer respectively. The user authorized an independent
  AI proxy to handle custody registration. The nine calibration decisions and
  the sealed pool metadata are recorded below.
- **Step 0 data scope:** Use the public maintainer sample for exploratory
  evaluation. Record its source and sampling limitations in the run report.
- **API budget:** The A/A round has a total cap of US$1, including simulation,
  scoring, normalization and retries. Use `--budget-usd 1` on the standard
  OpenAI GPT-6 Luna endpoint. The runner reserves at the documented maximum
  context and capped completion size before each provider call. It retains
  the full reservation if token usage is unavailable.
- **Proposed pilot set:** S01–S05 and E01–E05. Equal visible caps of 8 replies,
  or 18 for S01, with one common finalization opportunity. The first run should
  use A/A only. Keep approvals, exact model settings, runner revision, manifest
  digest, independent reviewer assignment and budget with the run record.
- **Primary measure:** Case-paired difference in remaining material,
  requester-resolvable targets. Primary comparison A vs B. B vs B+R and A vs
  B+R are product comparisons. Technical checks are tracked separately.
- **Scoring and failure:** Score available transcripts even when the arm fails.
  A missing score carries the full frozen target count, with failure flagged.
  Retain every assigned run. Claims require visible evidence. Count a supported
  target at the first sufficient message after the last reopening.
- **Held-out reservation:** Set aside a separate, still-unread source pool from
  repositories other than Ruff, uv and Polars, and synthetic families outside
  the pilot and development scenarios. Keep source IDs and targets with
  the independent custodian away from prompt and case tuning. No held-out run
  is assigned yet.
- **Before measured comparisons:** Complete author/maintainer role and comment
  metadata review where missing, obtain independent RD calibration, run
  pilot-budget A/A, and record the practical improvement and guardrail
  thresholds before A/B or B+R outcomes are viewed.

## M0 closeout record

The candidate manifest SHA-256 is
`ad9d858220b405b4230affaa29b7886f43648a32d079154a45f547407b9fa505`.
The bytes match the ten-case A/A rerun. The rerun used `gpt-6-luna`, seed 2,
the listed 8/18 reply caps and the standard endpoint budget wrapper with a
2048-token completion cap. Treat this hash as the calibrated candidate
version. Any edit to an opening, simulator policy or scoring target creates
a new version and requires a recorded calibration decision.

| Check | Evidence and decision |
| --- | --- |
| A/A scoring | The nine adjudications are accepted. Three of ten pairs differ by one residual question, paired MAE is 0.30, and the descriptive paired bootstrap interval for the mean difference is [−0.40, 0.20]. A averaged 0.55 residuals per case. |
| Rubric | Keep the current target scope for this calibrated version. Follow the first-sufficient-message rule and separate newly discovered acceptance gaps from the frozen-target score. Keep both raw judge outputs and the adjudicated result. |
| Long-history condition | The adaptive S01 runs remained short. The separate 15-reply controlled replay showed useful differences in draft representation, but it does not establish adaptive long-history effects or alter the A/A estimate. |
| B regression | A live call with a deliberately altered question field kept its valid patch and visible reply, logged the mismatch, and produced no false question event. This changes B's output handling before paired measurement. |
| Budget | The two full A/A batches, controlled long-history probes and B regression retained about US$0.706 in conservative reservations. This leaves about US$0.294 of the US$1 cap for this recorded sequence. Do not treat the unused amount as enough for a complete full-budget A/B/B+R run. |
| Formal readiness | The isolated held-out pool is registered. The formal effect threshold and formal measured-run authorization remain open. The latest runner and manifest need an exact source revision for replay. |

A candidate screening bar of 0.50 fewer residuals per case would exceed the
observed aggregate A/A band in magnitude. It would also require approximately
91% improvement from the adjudicated A mean, so it is a high bar for this
near-floor candidate set. Keep it as a sensitivity marker. Use the fixed
pilot targets and report raw paired counts and decision-quality guardrails
before considering a separately preregistered decision-quality study.

### Analysis rules for the next measured comparison

Record these rules before accessing new measured outputs. Use A vs B as the
primary comparison. Report B vs B+R and A vs B+R separately with the same
cases, visible reply caps and scoring criteria.

| Measure | Decision rule |
| --- | --- |
| Residual questions | Report raw per-case residuals and paired mean differences. Positive means fewer residuals for the second arm. Mark zero/zero pairs as ties. Keep 0.50 fewer questions per case as the predeclared sensitivity marker and report whether the observed A baseline leaves room for that improvement. A tie or inconclusive residual result cannot become a GO from a secondary finding. |
| Decision fidelity | Rate separately whether the transcript and resulting brief preserve the original goal, current adopted choice and requester-stated reason. Record a missing reason as unknown when none was given. When the requester changes scope, unresolved preferences, proposed choices and superseded choices must remain distinguishable from the current decision. |
| RD actionability | Use clear, conditional or missing. Clear requires a concrete next action with its owner. Conditional requires a specific prerequisite and its owner. A technical check may be actionable while unverified. Record the evidence before unblinding. |
| Severe guardrails | Report each invented commitment or verification, lost adopted scope or material reason, ignored explicit stop, or completion without explicit confirmation. A comparison with an added severe failure is not eligible for advancement before review. Compare additional questions, retries, latency and cost separately. |
| Missingness | Retain assignments, interrupted prefixes and all results. Score available transcripts. When an assigned run lacks an evaluable transcript, count applicable frozen targets as unresolved in the prespecified failure sensitivity and report the failure separately. Report complete pairs alongside all assigned runs. |

The current evidence is eligible for engineering iteration. Formal phase
advancement still needs a frozen practical threshold, blinded review,
target-requester evidence and a measured-run budget. The AI proxy sessions
remain exploratory.

### Held-out registration

The independent AI custodian acting in Doris's assigned role keeps the
manifest, case facts and reference targets outside the development workspace.
Only the following metadata was furnished in the evaluation handoff:

| Field | Value |
| --- | --- |
| Custodian | Independent AI proxy for Doris, authorized by the user |
| Version / case count | 1.0.0 / 4 |
| Manifest SHA-256 | `28319985c81585149023faf18deedf6f29c763dfa7e78972c2271685556d8ada` |
| Separation attestation | The agent independently generated synthetic cases from a custody brief with pilot and development families excluded. It did not consult repository files, pilot outputs or development material. The sealed artifact remains outside the repository. |

The developer does not need the underlying cases to complete this
registration. The measured-run budget is separate from the remaining
engineering balance. Including the interrupted proxy comparison, the first
engineering sequence retained approximately US$0.954 conservatively,
leaving about US$0.046 of the US$1 cap. The current wrapper requires about
US$0.212 available to reserve one further request. The user authorized an
additional US$1 for the next round, which is tracked separately.

## Paired engineering checks before M2

Use S02 (scope correction) and S05 (requester stop) to exercise the paired
runner after the B recovery fix. Keep the candidate-manifest reply caps and
use the same model and support roles for all three arms. Save the selected
manifest, source digests, seed, assigned runs and budget. The cases have
already been seen during development. Their outputs can uncover defects but
do not count as independent product evidence.

| Guardrail | Observable check |
| --- | --- |
| Scope and ownership | After an explicit change, separate original objective from current release. Preserve the requester's rationale and owner. No assistant-only proposal counts as adopted. |
| Stopping | Once an explicit stop is recorded, send no further discovery-model call or final summary request. Formal completion is allowed only after the current recommendation is explicitly confirmed. |
| Feasibility and next action | Preserve unknowns and identify the next investigation and its owner. A plausible implementation remains unverified unless the transcript supports it. |
| Reliability and cost | Retain failed sessions and invalid operations. Report provider attempts, delivered questions, latency and conservative spend. Budget exhaustion leaves a marked partial record. |

For human teach-back, mark **clear** when the requester can independently
explain the original goal, current choice and rationale, and one material
unknown when applicable. Mark **partial** when decision or rationale needs
prompting, and **missing** when the requester cannot explain the current
choice or an appropriate reason for deferring it. For blind RD actionability,
mark **clear** when the brief supports a concrete next action and owner,
**conditional** when RD can state the prerequisite and its owner, and
**missing** when RD must guess or seek basic context. Record the evidence
before resolving disagreements or showing model scores.

The two-case engineering check completed all six assigned sessions and
produced scores for each. Residual counts for A/B/B+R were 2/1/3 for the
scope-correction case and 0/0/1 for the stop case. B+R's planner failed
question/reply validation twice on the first scope-correction turn, so the
simulator did not get to supply the correction. In the stop case, B+R
recorded an explicit confirmation without a follow-up question. The preview
left the staffing verification owner's structured field unknown, although
the requester had named the pickup lead and the summary acknowledged this.
The run retained US$0.02272 in conservative reservations. These observed
failure modes inform engineering and do not establish an M2 result.

The next three-case AI-proxy repeat at source revision `117d8c5` plus the
recorded working-tree digests scored all nine assigned sessions. Residual
counts for A/B/B+R were 0/0/0 on S04 and E03, and 1/1/0 on S01.
On S01, B+R reached 18 requester replies, resolved the cancellation target
and preserved the limited first release. A and B stopped after seven and
five replies respectively. On S04, B+R still failed after two reviewer
output-limit responses. The available transcript received a residual score
of zero, illustrating why failure counts remain a separate guardrail.
The run made 168 provider calls and retained US$0.62562405 under the
additional US$1 cap, including two unreconciled reservations. The held-out
cases stayed sealed.

## M0 handoff

**2026-12-05 · M0 proxy closeout complete for engineering.** The user chose
public-source review and an independent AI RD reviewer for the prototype.
Collect the authorized target-workflow sample and human ratings when the
platform is ready for human testing.

| Exit check | Record |
| --- | --- |
| Step 0 | The local operator record `test-output/step0-public-rd-sample.md` documents selection and all 15 public clarifications. The independent proxy rechecked the source threads and agreed on all 15 classifications: 12 requester-resolvable, 3 requiring RD knowledge, 0 formed after output, and 0 unclear. See `test-output/m0-proxy-step0.md` for evidence and the limited decision-effect observations. Only public material was used under the user's approval for this proxy round. Target-workflow data access remains deferred. |
| Candidate version and A/A | The tracked `tests/fixtures/evaluation/pilot-candidates.json` matches the rerun manifest byte for byte at the SHA-256 above. All 20 assigned sessions across 10 pairs were scored, including the failed prefix. The raw results and nine accepted adjudications are in `test-output/pilot-aa-recalibrated.AELDja/`. The adjudicated record SHA-256 is `a38b3e92b10d55e72b369da82b565d623b76237e27bf6d1d6ef9db546283ec03`. |
| Public-source provenance | All ten linked clarification and reply IDs were matched to their public GitHub comments. E01: MichaReiser and DavidBuchanan314. E02: dhruvmanila and fraser-langton. E03: konstin and johnthagen. E04: zanieb and ehossack. E05: orlp and sslivkoff. The connector returned no exact comment timestamps. Preserve the existing role and evidence distinctions above. |
| Held-out custody | Four sealed synthetic cases are registered. Select the primary held-out comparison and freeze its settings before accessing the cases. |
| Independent RD calibration | A separate AI agent scored the anonymous packet across 20 transcripts and 46 targets. The human reviewer can later use `test-output/pilot-aa-recalibrated.AELDja/arthur-blind-review.md` by itself. Collect ratings before sharing any model scores or adjudications. Use the [independent scoring procedure](./EVALUATION.md#independent-rd-scoring-record). |
| Formal preregistration | Draft below. Human calibration, the practical threshold, guardrail tolerances, measured-run budget and resource-matched caps still need decisions. |

### Independent proxy RD reconciliation

The new blind review agreed on resolution status for 42 of 46 targets with
the original judge and 41 of 46 with the accepted adjudication. It rated 38
supported, 6 unresolved, 1 unsupported and 1 out of scope. All cited
message IDs were present in their respective transcripts. The five status
differences against the accepted adjudication involve two equipment-failure
consequences inferred from operating need, a missing first-release boundary,
whether coordinator-only scope removes a cancellation target, and whether
an unstated queue-reduction goal is unresolved or unsupported. Six jointly
supported targets have different resolution-message positions.

The proxy gives an A mean of 0.35 residuals per case versus 0.55 from the
accepted adjudication. Paired A/A MAE is 0.30 under both. The 0.50 sensitivity
marker exceeds the full possible average reduction from the proxy baseline.
Preserve the accepted scores and both sets of disagreement evidence for
human adjudication. The proxy scores and reconciliation are
`m0-proxy-rd-ratings.json` and `m0-proxy-rd-reconciliation.json` in
`test-output/pilot-aa-recalibrated.AELDja/`.

### Draft registration for a new measured pilot

Keep this registration in draft until the pending values below are recorded
and approved. Use earlier proxy runs for engineering and calibration.

| Item | Draft rule |
| --- | --- |
| Primary comparison | A vs B, paired by case. Positive means fewer residuals in B. |
| Secondary comparison | B vs B+R, paired by case, to estimate the incremental effect of Reviewer. |
| Product comparison | A vs B+R, paired by case. |
| Pilot assignments | S01–S05 and E01–E05. Record the manifest digest, source revision, dependency lock, prompt and schema digests, seed 2 and generated assignment order. |
| Conversation limits | Allow 8 requester replies, or 18 on S01. Give each arm the same single finalization opportunity at its reply cap. Honor explicit stops. Use an 8192-token completion cap for engineering and A/A calibration. Freeze the common cap before measured runs. |
| Model roles | Keep Discovery fixed across arms. Use a Judge from a different model family. Fix the Requester Simulator and Common Normalizer across arms. Record the provider, exact deployed model version and parameters for each role. Rerun pilot-budget A/A with the frozen role configuration before measured comparisons. |
| Failures | Keep every assigned run, including budget-blocked, invalid, interrupted and unstarted runs. Report complete pairs and the all-assignment failure sensitivity above. Report missing usage separately and retain its conservative reservation. |
| Held-out primary comparison | Propose A vs B on the four sealed cases. Confirm before access. Keep the manifest and targets with the custodian until the comparison, settings, analysis rules and budget are frozen. |
| Practical threshold | Choose the minimum paired mean decrease in residuals after human calibration and before viewing new measured comparisons. Keep 0.50 as a sensitivity marker. This is approximately 91% of the recorded adjudicated A baseline of 0.55. |
| Guardrail tolerances | Propose zero added severe failures. Freeze acceptable paired changes in failed runs, extra questions, latency and interaction burden before comparing arms. A secondary improvement cannot override a primary tie or inconclusive result. |

#### Cost and interaction measures

Run the product comparison under the same visible reply allowance, then
repeat B vs B+R under identical per-session Discovery limits for input and
output tokens, provider attempts and elapsed time. Include extraction,
review, proposal/planning and retries in these limits. Keep the simulator,
judge and normalizer fixed across arms and account for their costs separately.
Record the binding limit and retain partial runs when a limit is reached.
Before any paid measured run, freeze the numeric limits, per-role USD caps,
overall USD cap, provider pricing and conservative pre-call reservation rules.
The engineering balance is separate from the measured budget.

| Measure | Rule |
| --- | --- |
| Incremental cost per residual avoided | Report paired differences in input tokens, output tokens, provider attempts, USD and elapsed time alongside the residual difference. Divide the summed incremental cost by summed residuals avoided across the same pairs only when the net benefit is positive. Show the component deltas whenever the ratio is undefined. |
| Cost per effective decision | Count each distinct consequential choice once per session when the requester adopts it and supplies a rationale supported by the transcript. Track explicit, reasoned deferrals separately. Divide total session cost by the number of effective decisions and show zero-decision sessions separately. |
| Ineffective questions | Count delivered questions that repeat settled information, ask for a choice outside requester ownership, or ask for information that cannot affect an eligible decision. Review against the transcript prefix at the time of asking. Report counts and rates per delivered question and keep cases with no questions in the count analysis. |
| Premature convergence | Flag an assistant-initiated conclusion or request for confirmation while a consequential in-scope requester decision still requires clarification. Tag requester-directed stops and resource exhaustion separately. Record message evidence and the unresolved target. |
| Interaction burden | Record delivered questions, requester replies, time and any requester-directed stops. Ask human requesters after each session whether the interaction was worth the time and whether they would continue to answer another question. Report the responses alongside actual interaction counts. |

#### Human calibration and disagreements

Collect requester teach-back without showing the brief or model ratings.
Have an independent human RD reviewer score anonymized briefs with the
existing actionability rubric and provide evidence before seeing arm labels
or model scores. Use a second blinded human rating on the overlapping
transcript targets when checking model–human agreement. Save the original
ratings and evidence, report agreement and disagreement counts, and resolve
disputes with a blinded human adjudicator before unblinding. Retain
unresolved disagreements and report the sensitivity to either rating. Keep
RD actionability separate from the Judge's transcript residual scores.

#### Engineering readiness and freeze checklist

- Locked dependency sync and 57 local unit tests passed on the M1/M2
  working tree based on `a754448`. Tests cover Reviewer truncation retry,
  schema conditions and independent role routing. The minimal GitHub
  Actions workflow runs the locked suite on pushes and pull requests.
  [CI run #1](https://github.com/arthur422tp/SpecDialectic/actions/runs/47505223974)
  passed on `codex/m1-ci` at `470a421`. That branch contains the main
  baseline and the workflow. The 57-test evaluation working tree was
  verified locally.
- The authorized S04/S01 provider rerun scored all six assignments at
  seed 2 with 57 provider attempts and US$0.04241080 in reconciled
  conservative cost. The trace, manifest and source digests are in
  `test-output/m1-provider.JmvI0z`. The previous DNS-only attempt remains
  separately recorded as an unreconciled reservation.
- S04 A/B/B+R residuals were 0/0/0 after 2/1/3 requester replies. B+R
  reached requester stop without a provider error. B encountered two
  output-limit responses and ended in discovery failure.
- An isolated S04 B rerun at the 8192-token cap ended at requester stop
  after two replies, with one residual and no failed provider calls.
  The three proposal completions used 533, 1872 and 1664 output tokens.
  Eight provider calls cost US$0.00669385 under the US$0.25 cap. The
  generated case seed differed from the paired run because the manifest
  contained only S04. All observed outputs also fit under 2048, so this
  replay establishes that the earlier failure did not recur, without
  isolating the effect of the cap. See
  `test-output/s04-b-8192.L7YCGp/summary.json`.
- S01 A/B/B+R residuals were 3/2/1 after 1/2/1 requester replies.
  A and B reached requester stop and B+R reached confirmed convergence.
  The adaptive run did not exercise the 18-reply cap.
- The separately authorized controlled S01 replay used the same 15
  fixed requester replies for B and B+R. Both processed the full history
  without a failed turn. B returned the requested final summary. B+R
  retained the North-only release, coordinator cancellation rules and
  unverified RD-owned sync check in its last draft. The reservation guard
  blocked its final summary request before transmission, so neither
  final summary received a checklist rating. The partial trace records
  67 provider attempts and US$0.12212355 in reconstructed conservative
  cost under the US$0.33196515 cap. See
  `test-output/m1-provider.JmvI0z/controlled/partial-summary.json`.
- A separately authorized continuation reconstructed the B+R snapshot
  from the recorded 15-reply history and ran its final turn with the
  8192-token cap. The original B final summary was reused. The same
  model checklist scored both summaries 5/5 on original goal, current
  scope, RD verification, cancellation timing and cancellation authority.
  B+R remained exploring after its summary, with open booking and scope
  decisions. The continuation made five calls and cost US$0.01150330.
  This controlled replay uses model checklist ratings and the two final
  turns used different caps. The adaptive 18-reply condition remains
  unverified. See
  `test-output/m1-provider.JmvI0z/controlled/finalization-summary.json`.
- The CLI supports separate model roles, configurable per-role and overall
  USD caps, and per-assignment Discovery resource limits. Local model doubles
  exercise reservation and resource stops. Before formal M2, verify the pricing
  and request bounds for the selected deployments, rehearse the frozen settings,
  and record the measured-run revision and model versions.
- Obtain the human calibration ratings and freeze the practical threshold,
  quantitative guardrail tolerances, numeric budgets and held-out primary
  comparison before viewing new measured outcomes. No held-out material
  was accessed for this draft.


- A deterministic model-double rehearsal scored all 6 A/A development
  assignments and all 30 candidate A/B/B+R assignments at seed 2. All three
  S01 arms reached 18 simulated requester replies and the finalization step.
  This covers runner behavior at the cap. Live adaptive requester behavior
  and measured residual differences remain pending.
