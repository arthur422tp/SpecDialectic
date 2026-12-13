# Design Decisions

- **Document version:** 1.1.0
- **Design package:** v1.1.0
- **Doc status:** `planning-record` — not empirical findings
- **Last updated:** 2026-12-11
- **Authority:** linked documents define contracts.

## 1. Decision register

| ID | Decision | Status / authority |
|---|---|---|
| DD-001 | Experiment-first; only P0a | accepted — SPEC §5, §10–11 |
| DD-002 | Strong conversational A vs minimal stateful B; add B+R separately | accepted — EVALUATION §2 |
| DD-003 | Repository authoritative; LangGraph checkpoint is execution-only | accepted — ARCHITECTURE §2 |
| DD-004 | Stable semantic IDs, typed delta, raw-message evidence | accepted — DOMAIN_MODEL §2–4 |
| DD-005 | Source/stance/verification separate, current-proposition binding | accepted — DOMAIN_MODEL §4.3.1 |
| DD-006 | Envelope parsing then per-op validation, conflicting group rejection | accepted — DOMAIN_MODEL §4.2 |
| DD-007 | Resolve OPEN_QUESTION by supported revise | accepted — DOMAIN_MODEL §2 |
| DD-008 | Direct actions; at most one main question, all arms | accepted — QUESTION_PLANNER §2 |
| DD-009 | C only after targeted errors; no weighted ranking initially | experimental — QUESTION_PLANNER §4 |
| DD-010 | Old Semantic Reviewer renamed Turn Critic: OFF/SHADOW/optional D ACTIVE | experimental — ARCHITECTURE §4 |
| DD-011 | Transcript primary judge, normalized and native briefs secondary | accepted — EVALUATION §5–7 |
| DD-012 | Step 0, A/A, paired pilot and frozen protocol | accepted — EVALUATION §1–4, §10 |
| DD-013 | CLI/in-memory; no unnecessary persistence/concurrency | accepted — ARCHITECTURE §2 |
| DD-014 | Separate Handoff and Development Gate with human authority | accepted target; deferred — ROADMAP §2.3 |
| DD-015 | Versioned negotiation, PM/RD workspaces | deferred — ROADMAP §2 |
| DD-016 | Logical LLM Wiki per project, authorized reuse and human-approved updates | accepted target; deferred to P1 — ROADMAP §3 |
| DD-017 | Workspace-wide Global Wiki and cross-project promotion | explicitly workspace-scoped, unscheduled — ROADMAP §3.1 |
| DD-018 | Learned ranking, numeric adaptive stopping, advanced retrieval | deferred — ROADMAP §4.2 |
| DD-019 | Unbounded internal loops, AI approvals, forced every-utterance review | rejected — SPEC §1–2 |
| DD-020 | Product goal is decision-guided requirement formation, not information collection alone | accepted — SPEC §1–3; H7 experimental |
| DD-021 | Independent Discovery Reviewer assesses next-step utility, not completeness | accepted B+R product behavior; H8 experimental — QUESTION_PLANNER §5 |
| DD-022 | No fixed session length; one turn = one run; normal completion requires latest CONVERGED and user confirmation; pause/export allowed | accepted — ARCHITECTURE §3A; DOMAIN_MODEL §6 |
| DD-023 | Preserve user decision rationale with source; reaffirmation counts as possible value, no incentive to change | accepted — DOMAIN_MODEL §2; EVALUATION §7 |
| DD-024 | Early novice requester pilot in P0a, independent RD teach-back | accepted protocol; 3–5 tentative sample — EVALUATION §4.2 |
| DD-025 | First B+R implementation separate calls extract/review/plan, three ordinary, four total attempts | accepted initial implementation choice; measure cost — ARCHITECTURE §3A |
| DD-026 | Residual count retained primary; decision ownership and mutual explanation required for product interpretation | accepted — EVALUATION §6–10 |
| DD-027 | Persistent RD handoff pilot | PostgreSQL + Docker Compose, account identity and scoped authorization — IMPLEMENTATION_PLAN §6 |
| DD-028 | Session, Project and workspace-wide Wiki | boundaries defined now; Wiki schema and retrieval follow the first use case — ROADMAP §3.1 |
| DD-029 | Turn-local interrupt ≠ long-running session run; checkpoint is execution-only | accepted — phase 3; ARCHITECTURE §2 |
| DD-030 | SSE transport ≠ business commit; authoritative view is `done` / JSON response | accepted — phase 4; ARCHITECTURE §2, §5 |
| DD-031 | Committed conversation rows authoritative in `discovery_messages`; `state_schema_version` separate from CAS `state_version` | accepted — ARCHITECTURE §6.1; DEVELOPMENT platform persistence |
| DD-032 | Committed question_events authoritative in `discovery_question_events`; schema 3; items later moved by DD-033 | accepted — ARCHITECTURE §6.1; DEVELOPMENT platform persistence |
| DD-033 | Current-draft RequirementItem rows authoritative in `discovery_items` (replace-set sync); string notes may remain in session jsonb; schema 4; not full item history | accepted — ARCHITECTURE §6.1; DEVELOPMENT platform persistence |
| DD-034 | Freeze P0b／P0c／P1 product expansion and further state-blob table splits until M2 human／blind-RD evidence; engineering hygiene already landed may finish | accepted — SPEC §5／§10; IMPLEMENTATION_PLAN §4; M2_EVIDENCE_RUNBOOK |

## 2. Open decisions

- P0a model/provider/prompt, rubric calibration, corpus consent, practical improvement thresholds, human reviewers and cost budgets. No numeric utility function or convergence guarantee yet.
- Whether rationale field improves quality vs extracting at export, and whether combined reviewer/planner reduces cost without impairing review, to be tested if warranted; do not change frozen comparison silently.
- P0c active baseline during pending newer submission remains open; do not revise existing gate rules.
- P1 Wiki storage and Markdown/OKF profile, permissions, retrieval chosen only when needed; global is not dependency.
- Alternative research if residual tie but export or decision-formation evidence improves: ITERATE under current H1-first protocol and separately preregister/approve alternative study.

## 3. Revision policy

This index preserves decision IDs from v1.0.0; DD-010 and DD-018 clarified to distinguish turn critic and qualitative convergence. New decisions DD-020–026 record v1.1.0 scope. DD-029 records the phase 3 turn-local interrupt boundary. DD-030 records that SSE is transport only and the committed UI view is `done` or a JSON response. Update authoritative and dependent docs together; stage progression requires evidence and explicit decision. Reconstructed from accessible v1.0.0 source; no empirical evidence, code or repository changes.
