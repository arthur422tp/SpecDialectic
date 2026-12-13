# M2 Evidence Runbook

- **Last updated:** 2026-12-13
- **Authority:** [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) §4; [EVALUATION.md](./EVALUATION.md); [SPEC.md](../SPEC.md) §10
- **Status:** Engineering readiness checklist — human recruitment and measured freeze remain pending

## 0. Scope lock

Product feature expansion for P0b／P0c／P1 and further state-blob table splits is frozen (DD-034) until this runbook produces M2 evidence and an explicit phase decision. Finish only in-flight persistence hygiene such as `discovery_items` (schema 4).

## 1. What “done” means for M2

| Track | Minimum evidence |
|---|---|
| Paired engineering comparison | Frozen A／B／B+R protocol on the same manifest; report residual count and guardrails |
| Human requester pilot | 3–5 consenting requesters with real authorized tasks on B+R web; no prompt coaching |
| Blind RD next-action | Independent RD reads transcript／export and names the next action without seeing arm labels |
| Phase gate | Apply EVALUATION §10: GO／ITERATE／STOP — residual tie alone is not GO |

Do not claim product validation from the 2026-12-06 AI-proxy pilot alone.

## 2. Pre-recruitment engineering checklist

Use the single-machine B+R pilot for requesters unless the study explicitly needs accounts／handoff.

1. Deploy behind HTTPS reverse proxy to loopback (`127.0.0.1:8765` or `PILOT_PORT`).
2. Set `DISCOVERY_PILOT_CODE` to an unguessable access code.
3. Pass `--origin https://<public-host>` matching the public origin exactly.
4. Verify from a participant device: login／code gate, one full B+R turn, pause／resume, confirm, Markdown export.
5. Document provider／model IDs, trace path (`discovery-traces/`), retention, and who may read traces.
6. Rehearse one end-to-end B+R session with the same budget settings you will freeze.

Platform Compose remains available when the study needs login and RD handoff; keep the pilot path primary for M2 requester exploration unless protocol says otherwise. See [DEVELOPMENT.md](../DEVELOPMENT.md) “Invited remote participants” and “Platform HTTPS”.

## 3. Protocol freeze before measured runs

Before recruiting measured participants:

- Freeze case manifest, arm order, model／endpoint／temperature／attempt caps, and scoring rubric version.
- Record A／A noise summary and judge calibration notes from development cases.
- Hide arm labels from blind RD reviewers.
- Split development vs held-out; do not tune prompts on held-out after freeze.

## 4. Human pilot session script (exploratory)

1. Consent and task authorization confirmed offline.
2. Give URL + access code only — no prompt coaching, no missing-field hints.
3. Participant states original goal in their own words (teach-back).
4. Run B+R until pause／confirm／export or budget stop.
5. Capture: current choice + reason, remaining unknowns, reluctance to send to RD, negative cases.
6. Blind RD reviews transcript／export and writes the next action.

## 5. Decision after evidence

| Outcome | Action |
|---|---|
| Clear benefit vs strong A with acceptable cost／guardrails | Explicit GO toward P0b interactive discovery |
| Residual tie／artifact-only gains | ITERATE under current protocol; do not open P0c |
| Harm, coaching dependence, or blocked recruitment | Disclose; STOP or redesign study — do not expand features to compensate |

## 6. Current repo readiness (2026-12-13)

| Item | Ready? |
|---|---|
| B／B+R graphs, typed patches, confirm／export | Yes |
| Pilot web + `DISCOVERY_PILOT_CODE` + origin binding | Yes |
| Platform Postgres persistence（messages／events／items schema 4） | Yes |
| HTTPS participant deploy + recruitment | Operator action required |
| Frozen measured protocol + human RD calibration | Pending |
| Held-out paired M2 report | Pending |
