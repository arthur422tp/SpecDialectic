# Product Scenarios

- **Version:** 1.1.0
- **Status:** Illustrative planning scenarios, not frozen evaluation fixtures or acceptance requirements
- **Authority:** [SPEC.md](../SPEC.md), [ROADMAP.md](./ROADMAP.md); experimental fixtures follow [EVALUATION.md](./EVALUATION.md).

All scenarios are synthetic. They describe desired behavior rather than demonstrated capability. Do not copy answers or scoring targets from these examples into held-out evaluation prompts.

## S1 — Explore an initially solution-first request (P0a)

PM asks for an AI dashboard that shows factory production. The discussion first identifies the pain point (manual monitoring), intended users and desired outcomes. It compares dashboard and anomaly notifications without adopting either prematurely. PM chooses a daily summary. Data update frequency and access remain unknown and are marked as such. Export shows goal, chosen scope, alternatives, unresolved technical facts and evidence. Independent Discovery Reviewer asks whether any remaining requester-actionable discussion could materially change the next step. If no, recommend convergence; user explains why daily summary fits and confirms or continues. Data frequency/access remain RD investigation, not forced PM answers. No formal approval or development readiness is claimed.

## S2 — Change of mind and information overload (P0a)

PM supplies a long description with KPI thresholds, user roles, exclusions and preferred frequency, then changes daily reports to weekly. Stable IDs and supported revisions preserve the unrelated constraints. Old adoption evidence must not silently apply to a new frequency. An earlier omitted qualifier may be corrected using the original message. An answered open question is revised into an appropriate decision or context. One invalid operation does not destroy independent valid operations; the visible saved-state rendering shows what actually committed.

## S3 — Versioned PM/RD negotiation (P0c; deferred)

PM confirms and submits v1 of a reporting request even though a data access question is unresolved but assigned to an owner. RD evaluates v1, requests evidence and identifies technical constraints. PM may edit a separate draft without rewriting v1; a material change needs a new submission, while evidence-only updates may continue the same version. RD verifies answers and accepts readiness only for the applicable version and evidence. A new version never inherits old approval automatically. The active baseline during a pending newer version is an explicit open design decision (ROADMAP §2.5).

## S4 — Project knowledge reuse (P1; deferred)

In Project A, RD verifies an API updates every five minutes. A knowledge proposal cites the source, scope and owner; a human approves inclusion in Project A Wiki. Later in the same project, PM requests second-level notifications. Discovery retrieves the relevant entry, flags the mismatch and supports a tradeoff discussion. It does not independently declare feasibility or overwrite the requirement. A stale entry is surfaced for revalidation. Project B cannot retrieve Project A's Wiki by default. No Global Wiki is required.

## S5 — Reaffirm rather than change a choice (P0a)

User wants instant defect alerts. AI compares daily digest and immediate action with balanced tradeoffs; user explains that a production line must be stopped within five minutes. Preserve original alert decision and user reason. No requirement change is necessary; discussion improves understanding. RD investigates latency and alert data availability. Do not reward switching to cheaper scope.

## S6 — Convergence, pause and resumption (P0a)

User cannot establish when source data arrives. Reviewer finds no further valuable requester action; RD can investigate the timing, so recommend convergence with unknown owner/next step explicitly disclosed. If there is no usable next step at all without essential prerequisites, return BLOCKED instead. If user stops early or reviewer times out, export a clearly incomplete draft and pause; no PASS. If user adds a new constraint after recommendation, old recommendation cannot be confirmed; run new turn even if patch is empty. Completion is user-confirmed exploration, not readiness to code.

## S7 — Pilot teach-back (P0a)

A participant unfamiliar with prompting brings a real, authorized request. Without teaching them how to fill a form, observe exploration and export. Ask them to describe their original goal, current choice and why, without viewing the AI draft initially. Blind RD describes a concrete next step and necessary verification. If either cannot explain, record the mismatch even if residual clarification score is low. These examples remain synthetic illustrations, not frozen cases.
