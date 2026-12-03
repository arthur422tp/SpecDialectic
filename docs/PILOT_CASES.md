# P0a pilot case candidates

- **Status:** 10 candidates for review, before protocol freeze
- **Composition:** 5 new synthetic cases and 5 public issue adaptations
- **Protocol:** [EVALUATION.md](./EVALUATION.md#3-dataset-design)

Select and freeze eligible cases before any measured run. The three cases in
`aa-development.json` have already been used for tuning or engineering checks
and remain in development. None of the cases below has been run. Set aside the
held-out source pool before selection. Keep related threads, repositories where
feasible, and synthetic task families out of both splits. The held-out pool and
its mapping still need a designated owner.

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
