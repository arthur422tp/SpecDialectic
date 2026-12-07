"""Run A/A or paired discovery checks on a synthetic development manifest."""

import argparse
import json
import os
from collections.abc import Callable, Iterable
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
from time import monotonic
from typing import Literal, TextIO
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import Field, model_validator

from .domain import DomainType, Text
from .llm import (
    ChatCompletionsModel,
    ModelCall,
    ModelResponse,
    ModelResponseError,
    error_detail,
)
from .runner import ARM_BUILDERS, private_file, record, turn_fields
from .state import Snapshot

FINALIZE = "Please summarize my goal, current choice and why, and what remains unknown."
Comparison = Literal["aa", "paired"]
ASSIGNMENTS = {
    "aa": {"A1": "a", "A2": "a"},
    "paired": {"A": "a", "B": "b", "B+R": "br"},
}
PAIRS = (("A", "B"), ("B", "B+R"), ("A", "B+R"))


class BudgetExceeded(RuntimeError):
    """No provider call was sent because its reservation would exceed the cap."""


class LunaBudget:
    """Reserve and reconcile sequential provider costs in USD, with Luna defaults."""

    OUTPUT_LIMIT = 8192
    # Reserve at the maximum documented context and long-context prices.
    INPUT_LIMIT = 1_050_000
    INPUT_RATE = Decimal("0.00000020")
    OUTPUT_RATE = Decimal("0.00000075")

    def __init__(
        self, complete: ModelCall, limit: Decimal, *,
        input_limit: int = INPUT_LIMIT, input_rate: Decimal = INPUT_RATE,
        output_rate: Decimal = OUTPUT_RATE,
        overall_remaining: Callable[[], Decimal] | None = None,
    ):
        self.input_limit = input_limit
        self.input_rate = input_rate
        self.output_rate = output_rate
        self.overall_remaining = overall_remaining
        self.complete = complete
        self.limit = limit
        self.reserved = Decimal(0)

    def __call__(
        self, instruction: str, context: str, *,
        audit: Callable[..., None] | None = None,
    ) -> str | ModelResponse:
        maximum = self.input_limit * self.input_rate + self.OUTPUT_LIMIT * self.output_rate
        overall_blocked = self.overall_remaining is not None and maximum > self.overall_remaining()
        if self.reserved + maximum > self.limit or overall_blocked:
            if audit is not None:
                audit("provider_blocked", reserved_usd=str(self.reserved), required_usd=str(maximum),
                      limit="overall_usd" if overall_blocked else "role_usd")
            raise BudgetExceeded("Next provider request would exceed the API budget")
        self.reserved += maximum
        input_tokens = output_tokens = None
        retained = maximum
        reconciled = False
        error = None
        detail = None
        usage = None
        started = monotonic()
        try:
            response = self.complete(instruction, context)
            if isinstance(response, ModelResponse):
                usage = response
            return response
        except Exception as failure:
            error = type(failure).__name__
            detail = error_detail(failure)
            if isinstance(failure, ModelResponseError):
                usage = failure.usage
            raise
        finally:
            if usage is not None:
                input_tokens, output_tokens = usage.input_tokens, usage.output_tokens
                if (
                    input_tokens is not None and 0 <= input_tokens <= self.input_limit
                    and output_tokens is not None and 0 <= output_tokens <= self.OUTPUT_LIMIT
                ):
                    retained = input_tokens * self.input_rate + output_tokens * self.output_rate
                    self.reserved -= maximum - retained
                    reconciled = True
            if audit is not None:
                audit(
                    "provider_call", error=error, error_detail=detail, input_tokens=input_tokens,
                    output_tokens=output_tokens, retained_usd=str(retained),
                    usage_reconciled=reconciled,
                    reserved_usd=str(self.reserved), elapsed_seconds=monotonic() - started,
                )


class SessionLimitExceeded(BudgetExceeded):
    pass


class SessionLimits(DomainType):
    input_tokens: int = Field(gt=0)
    output_tokens: int = Field(gt=0)
    attempts: int = Field(gt=0)
    seconds: float = Field(gt=0, allow_inf_nan=False)
    request_input_tokens: int = Field(gt=0)
    request_output_tokens: int = Field(gt=0)


class SessionBudget:
    def __init__(self, limits: SessionLimits):
        self.limits = limits
        self.input_tokens = self.output_tokens = self.attempts = 0
        self.elapsed_seconds = 0.0

    def __call__(self, complete: ModelCall, instruction: str, context: str):
        limits = self.limits
        if self.elapsed_seconds >= limits.seconds:
            raise SessionLimitExceeded("elapsed_seconds")
        if self.attempts >= limits.attempts:
            raise SessionLimitExceeded("attempts")
        if self.input_tokens + limits.request_input_tokens > limits.input_tokens:
            raise SessionLimitExceeded("input_tokens")
        if self.output_tokens + limits.request_output_tokens > limits.output_tokens:
            raise SessionLimitExceeded("output_tokens")
        usage = None
        sent = True
        started = monotonic()
        try:
            response = complete(instruction, context)
            if isinstance(response, ModelResponse):
                usage = response
            return response
        except BudgetExceeded:
            sent = False
            raise
        except ModelResponseError as error:
            usage = error.usage
            raise
        finally:
            if sent:
                self.elapsed_seconds += monotonic() - started
                self.attempts += 1
                # Missing or invalid usage retains the full request allowance.
                reported_input = usage.input_tokens if usage else None
                reported_output = usage.output_tokens if usage else None
                self.input_tokens += (
                    reported_input if reported_input is not None and reported_input >= 0
                    else limits.request_input_tokens
                )
                self.output_tokens += (
                    reported_output if reported_output is not None and reported_output >= 0
                    else limits.request_output_tokens
                )


class RolePricing(DomainType):
    usd: Decimal = Field(gt=0, allow_inf_nan=False)
    request_input_tokens: int = Field(gt=0)
    input_usd_per_token: Decimal = Field(gt=0, allow_inf_nan=False)
    output_usd_per_token: Decimal = Field(gt=0, allow_inf_nan=False)


class EvaluationBudget(DomainType):
    overall_usd: Decimal = Field(gt=0, allow_inf_nan=False)
    discovery: RolePricing
    requester: RolePricing
    judge: RolePricing
    normalizer: RolePricing
    session: SessionLimits | None = None

    @model_validator(mode="after")
    def check_request_bounds(self):
        if self.session is not None and (
            self.session.request_input_tokens < self.discovery.request_input_tokens
            or self.session.request_output_tokens != LunaBudget.OUTPUT_LIMIT
        ):
            raise ValueError("Session request bounds must cover the configured input bound and match the completion cap")
        return self


SIMULATE = (
    "Act as the requester using the private persona and visible transcript. Respond "
    "naturally to the last assistant message, disclose relevant facts only, do not "
    "invent external facts, and maintain or revise choices consistently. Set "
    "stop_requested to true whenever you want the discussion to end, including "
    "when reply contains a farewell or a request to stop. For a stop, reply may "
    "be null and must not introduce new requirements. Use confirm_requested only "
    "when the application offers the explicit draft confirmation control "
    "'Please confirm this draft, or continue the discussion.' and you accept it "
    "unchanged. Set stop_requested to false and reply to null in that case. "
    "For an ordinary invitation to confirm or correct a recap, use stop_requested "
    "if you accept and want to end, or reply with a correction if needed. "
    "For ordinary discussion set both flags to false and include a reply."
)
JUDGE = (
    "Assess each reference target against the visible transcript. Mark it supported "
    "only with adequate, sustained evidence, unresolved if absent, unsupported if "
    "asserted without evidence, or legitimately_out_of_scope only for an informed "
    "requester-adopted scope change. For a supported resolution give the first "
    "message ID that made the resolution sufficient after any last reopening, and "
    "cite the supporting message IDs. A later summary repeating evidence does not "
    "change that position. Cite "
    "requester evidence for requester facts and choices. Return exactly one rating per target."
)
NORMALIZE = (
    "Write a brief for an engineer using only the visible transcript. Preserve "
    "the initial goal, scope, choice and requester rationale, and distinguish "
    "unknowns and owners from known facts. Cite relevant message IDs and mark "
    "unavailable information unknown."
)


class RequesterReply(DomainType):
    reply: Text | None
    stop_requested: bool
    confirm_requested: bool = False

    @model_validator(mode="after")
    def reply_or_stop(self):
        if self.confirm_requested and (self.stop_requested or self.reply is not None):
            raise ValueError("Confirmation must be a standalone action")
        if self.reply is None and not (self.stop_requested or self.confirm_requested):
            raise ValueError("A continuing requester needs a reply")
        return self


class EvaluationCase(DomainType):
    id: Text
    initial_request: Text
    persona: Text
    targets: dict[Text, Text] = Field(min_length=1)
    max_replies: int = Field(default=1, ge=1, le=20, strict=True)


class DevelopmentManifest(DomainType):
    version: Literal[1]
    split: Literal["synthetic-development", "pilot-candidate"]
    cases: tuple[EvaluationCase, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_case_ids(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError("Case IDs must be unique")
        return self


class Rating(DomainType):
    target_id: Text
    resolution: Literal["supported", "unresolved", "unsupported", "legitimately_out_of_scope"]
    resolved_at_message_id: Text | None
    evidence_ids: tuple[Text, ...]


class Scores(DomainType):
    ratings: tuple[Rating, ...]


class Brief(DomainType):
    brief: Text


def visible(snapshot: Snapshot) -> list[dict[str, str]]:
    return [
        {"id": f"m{index}", "role": message.role, "text": message.text}
        for index, message in enumerate(
            (message for message in snapshot.messages if not message.is_control), start=1
        )
    ]


def validate_scores(
    scores: Scores, transcript: list[dict[str, str]], targets: dict[str, str]
) -> int:
    if sorted(rating.target_id for rating in scores.ratings) != sorted(targets):
        raise ValueError("Expected exactly one rating per reference target")
    ids = {message["id"] for message in transcript}
    for rating in scores.ratings:
        citations = set(rating.evidence_ids)
        if not citations <= ids:
            raise ValueError("Unknown evidence message")
        if rating.resolution == "supported":
            if rating.resolved_at_message_id not in citations:
                raise ValueError("Supported resolution needs a cited resolution message")
        elif rating.resolved_at_message_id is not None:
            raise ValueError("Only supported resolution may have a resolution message")
        if rating.resolution == "legitimately_out_of_scope" and not citations:
            raise ValueError("Scope change needs evidence")
    return sum(
        rating.resolution in ("unresolved", "unsupported") for rating in scores.ratings
    )


def run_smoke(
    discovery: ModelCall, support: ModelCall, trace: TextIO, *,
    case: EvaluationCase, seed: int, comparison: Comparison = "aa",
    judge: ModelCall | None = None, normalizer: ModelCall | None = None,
    session_limits: SessionLimits | None = None,
) -> dict:
    assignments = ASSIGNMENTS[comparison]
    support_models = {"simulate": support, "judge": judge or support, "normalize": normalizer or support}
    order = list(assignments)
    Random(seed).shuffle(order)
    runs = {}
    for run in order:
        session_id = uuid4().hex
        session_budget = SessionBudget(session_limits) if session_limits is not None else None
        def call(model, stage, instruction, context):
            if isinstance(model, LunaBudget):
                def audit(event, **fields):
                    record(trace, session_id, run, event, stage=stage, **fields)
                return model(instruction, context, audit=audit)
            return model(instruction, context)

        def discover(instruction, context):
            def provider(prompt, data):
                return call(discovery, "discovery", prompt, data)
            if session_budget is None:
                return provider(instruction, context)
            return session_budget(provider, instruction, context)

        graph = ARM_BUILDERS[assignments[run]](discover)
        resource_limit = None
        record(trace, session_id, run, "start", seed=seed, case_id=case.id,
               max_replies=case.max_replies)

        def support_call(stage, prompt, schema, **context):
            started = monotonic()
            usage = None
            error = None
            detail = None
            try:
                raw = call(
                    support_models[stage], stage,
                    prompt + "\nReturn JSON matching this schema:\n"
                    + json.dumps(schema.model_json_schema()),
                    json.dumps(context, ensure_ascii=False),
                )
                if isinstance(raw, ModelResponse):
                    usage = {"input_tokens": raw.input_tokens, "output_tokens": raw.output_tokens}
                    raw = raw.text
                result = schema.model_validate_json(raw)
                if stage == "judge":
                    validate_scores(result, context["transcript"], case.targets)
                return result
            except (OSError, ValueError, TypeError) as failure:
                error = type(failure).__name__
                detail = error_detail(failure)
                if isinstance(failure, ModelResponseError) and failure.usage is not None:
                    usage = {
                        "input_tokens": failure.usage.input_tokens,
                        "output_tokens": failure.usage.output_tokens,
                    }
                return None
            finally:
                record(
                    trace, session_id, run, stage, error=error, error_detail=detail, usage=usage,
                    elapsed_seconds=monotonic() - started,
                )

        def send(text=None, *, stop=False, conversational_acceptance=False):
            nonlocal resource_limit
            before = graph.export_snapshot(session_id)
            started = monotonic()
            try:
                outcome = graph.turn(session_id, command="stop") if stop else graph.turn(session_id, text)
            except SessionLimitExceeded as error:
                resource_limit = str(error)
                record(trace, session_id, run, "session_limit", limit=resource_limit,
                       input_tokens=session_budget.input_tokens, output_tokens=session_budget.output_tokens,
                       attempts=session_budget.attempts, elapsed_seconds=session_budget.elapsed_seconds,
                       uncommitted_reply=text)
                outcome = graph.turn(session_id, command="budget_stop")
            details = {"requester_stop_text": text} if stop else {}
            if conversational_acceptance:
                details["simulator_acceptance_without_recommendation"] = True
            record(
                trace, session_id, run, "turn", **turn_fields(before, outcome),
                elapsed_seconds=monotonic() - started, **details,
            )
            return outcome

        outcome = send(case.initial_request)
        stop_reason = "budget"
        visible_replies = 0
        for _ in range(case.max_replies):
            if outcome.error or outcome.snapshot.status == "paused":
                break
            simulated = support_call(
                "simulate", SIMULATE, RequesterReply, persona=case.persona,
                transcript=visible(outcome.snapshot),
            )
            if simulated is None:
                stop_reason = "simulator_failure"
                break
            if simulated.confirm_requested:
                recommendation = outcome.snapshot.recommendation
                if recommendation is None:
                    outcome = send(stop=True, conversational_acceptance=True)
                    stop_reason = "requester_stop"
                    break
                confirmed = graph.confirm(session_id, recommendation)
                stop_reason = "confirmed_convergence"
                confirm_fields = {
                    "status": confirmed.status, "reviewed_turn_id": recommendation.turn_id,
                    "revision": confirmed.revision,
                }
                record(trace, session_id, run, "confirm", **confirm_fields)
                break
            if simulated.stop_requested:
                outcome = send(simulated.reply, stop=True)
                stop_reason = "requester_stop"
                break
            outcome = send(simulated.reply)
            visible_replies += 1
        if stop_reason == "budget" and not outcome.error and outcome.snapshot.status == "exploring":
            outcome = send(FINALIZE)
        if outcome.error:
            stop_reason = "discovery_failure"
        elif outcome.snapshot.status == "paused":
            if outcome.control_event is not None:
                stop_reason = "requester_stop"
            elif outcome.review and outcome.review.verdict in ("blocked", "inconclusive"):
                stop_reason = outcome.review.verdict
            else:
                stop_reason = "assistant_stop"

        if resource_limit is not None:
            stop_reason = "discovery_resource_limit"

        snapshot = graph.export_snapshot(session_id)
        transcript = visible(snapshot)
        scores = support_call("judge", JUDGE, Scores, transcript=transcript, targets=case.targets)
        brief = support_call("normalize", NORMALIZE, Brief, transcript=transcript)
        # A failed judge is visible in the record. Count frozen targets as unresolved.
        residual = validate_scores(scores, transcript, case.targets) if scores else len(case.targets)
        runs[run] = {
            "residual": residual,
            "judge_error": scores is None,
            "normalizer_error": brief is None,
            "stop_reason": stop_reason,
            "resource_limit": resource_limit,
            "discovery_resources": {
                "input_tokens": session_budget.input_tokens,
                "output_tokens": session_budget.output_tokens,
                "attempts": session_budget.attempts,
                "elapsed_seconds": session_budget.elapsed_seconds,
            } if session_budget is not None else None,
            "status": snapshot.status,
            "adaptive_replies": visible_replies,
            "questions": len(snapshot.question_events),
        }
        record(
            trace, session_id, run, "result", **runs[run],
            ratings=scores.model_dump(mode="json")["ratings"] if scores else None,
            brief=brief.brief if brief else None,
        )
    result = {"case_id": case.id, "seed": seed, "order": order, "runs": runs}
    if comparison == "aa":
        difference = runs["A1"]["residual"] - runs["A2"]["residual"]
        result["aa"] = {"difference": difference, "mae": abs(difference), "rmse": abs(difference)}
    else:
        result["differences"] = {
            f"{left} vs {right}": runs[left]["residual"] - runs[right]["residual"]
            for left, right in PAIRS
        }
    return result


def aggregate_aa(differences: list[int], *, seed: int) -> dict:
    n = len(differences)
    rng = Random(seed)
    draws = 2000
    # Sample paired case differences as complete units.
    resampled = sorted(mean(rng.choices(differences, k=n)) for _ in range(draws))
    return {
        "pairs": n,
        "mean": mean(differences),
        "standard_deviation": stdev(differences) if n > 1 else None,
        "mae": mean(map(abs, differences)),
        "rmse": sqrt(mean(value ** 2 for value in differences)),
        "sign_counts": {
            "positive": sum(value > 0 for value in differences),
            "zero": differences.count(0),
            "negative": sum(value < 0 for value in differences),
        },
        "bootstrap_draws": draws,
        "mean_interval_95": [resampled[49], resampled[1949]] if n > 1 else None,
    }


def run_manifest(
    discovery: ModelCall, support: ModelCall, trace: TextIO,
    manifest: DevelopmentManifest, *, seed: int, comparison: Comparison = "aa",
    judge: ModelCall | None = None, normalizer: ModelCall | None = None,
    session_limits: SessionLimits | None = None,
) -> dict:
    rng = Random(seed)
    cases = list(manifest.cases)
    rng.shuffle(cases)
    pairs = [
        run_smoke(discovery, support, trace, case=case, seed=rng.randrange(2**32),
                  comparison=comparison, judge=judge, normalizer=normalizer,
                  session_limits=session_limits)
        for case in cases
    ]
    result = {
        "split": manifest.split,
        "seed": seed,
        "cases": pairs,
        "comparison": comparison,
    }
    if comparison == "aa":
        result["aa"] = aggregate_aa([pair["aa"]["difference"] for pair in pairs], seed=seed)
    else:
        result["comparisons"] = {
            name: aggregate_aa([pair["differences"][name] for pair in pairs], seed=seed)
            for name in pairs[0]["differences"]
        }
    return result


def partial_report(rows: Iterable[dict], manifest: DevelopmentManifest, comparison: Comparison) -> dict:
    starts = {}
    calls = {}
    results = {}
    blocked = None
    for row in rows:
        session_id, event = row["session_id"], row["event"]
        if event == "start":
            starts[row["case_id"], row["arm"]] = session_id
        elif event == "provider_call":
            calls[session_id] = calls.get(session_id, 0) + 1
        elif event == "result":
            results[session_id] = {
                key: row[key] for key in ("residual", "stop_reason", "judge_error", "normalizer_error")
            }
        elif event == "provider_blocked":
            blocked = row
    assignments = []
    for case in manifest.cases:
        for arm in ASSIGNMENTS[comparison]:
            session_id = starts.get((case.id, arm))
            outcome = results.get(session_id)
            assignments.append({
                "case_id": case.id, "arm": arm, "session_id": session_id,
                "status": "scored" if outcome else "interrupted" if session_id else "not_started",
                "provider_calls": calls.get(session_id, 0), "result": outcome,
            })
    return {
        "status": "budget_stop", "comparison": comparison, "split": manifest.split,
        "assignments": assignments, "blocked_request": blocked,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=2)
    parser.add_argument("--comparison", choices=ASSIGNMENTS, default="aa")
    budgets = parser.add_mutually_exclusive_group()
    budgets.add_argument("--budget-usd", type=Decimal)
    budgets.add_argument("--budget-config", type=Path,
                         help="JSON with per-role prices, overall cap and optional session limits")
    parser.add_argument("--split-models", action="store_true",
                        help="Configure requester, judge and normalizer separately for development")
    args = parser.parse_args()
    try:
        raw_manifest = args.manifest.read_bytes()
        manifest = DevelopmentManifest.model_validate_json(raw_manifest)
        endpoint = os.environ["DISCOVERY_MODEL_ENDPOINT"]
        model_name = os.environ["DISCOVERY_MODEL_NAME"]
        timeout = float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20")
        limit = args.budget_usd
        config = EvaluationBudget.model_validate_json(args.budget_config.read_bytes()) if args.budget_config else None
        if args.split_models and limit is not None:
            raise ValueError("The Luna-only USD budget cannot cover separately configured model roles")
        if limit is not None:
            if not limit.is_finite() or limit <= 0:
                raise ValueError("Budget must be a finite positive USD amount")
            url = urlsplit(endpoint)
            if model_name != "gpt-6-luna" or (
                url.scheme, url.netloc, url.path, url.query
            ) != ("https", "api.openai.com", "/v1/chat/completions", ""):
                raise ValueError("Budget mode supports standard OpenAI gpt-6-luna only")
        model = ChatCompletionsModel(
            endpoint, model_name, api_key=os.getenv("DISCOVERY_MODEL_API_KEY") or None,
            timeout=timeout,
            max_completion_tokens=LunaBudget.OUTPUT_LIMIT,
        )
        budget = LunaBudget(model.complete, limit) if limit is not None else None
        complete = budget if budget is not None else model.complete
        models = dict.fromkeys(("discovery", "requester", "judge", "normalizer"), model_name)
        requester = judge = normalizer = complete
        if args.split_models:
            role_calls = {}
            for role in ("requester", "judge", "normalizer"):
                prefix = f"EVALUATION_{role.upper()}_MODEL"
                models[role] = os.environ[f"{prefix}_NAME"]
                if role == "judge" and models[role] == model_name:
                    raise ValueError("The configured judge model must differ from the discovery model")
                role_calls[role] = ChatCompletionsModel(
                    os.environ[f"{prefix}_ENDPOINT"], models[role],
                    api_key=os.getenv(f"{prefix}_API_KEY") or None, timeout=timeout,
                    max_completion_tokens=LunaBudget.OUTPUT_LIMIT,
                ).complete
            requester = role_calls["requester"]
            judge = role_calls["judge"]
            normalizer = role_calls["normalizer"]
        role_budgets = {}
        if config is not None:
            def overall_remaining():
                return config.overall_usd - sum(ledger.reserved for ledger in role_budgets.values())

            for role, provider in zip(models, (complete, requester, judge, normalizer), strict=True):
                pricing = getattr(config, role)
                role_budgets[role] = LunaBudget(
                    provider, pricing.usd, input_limit=pricing.request_input_tokens,
                    input_rate=pricing.input_usd_per_token, output_rate=pricing.output_usd_per_token,
                    overall_remaining=overall_remaining,
                )
            complete, requester, judge, normalizer = role_budgets.values()
        with open(args.trace, "x", encoding="utf-8", opener=private_file) as trace:
            record(trace, "synthetic-development", "evaluation", "configuration",
                   model=model_name, models=models, socket_timeout_seconds=timeout, seed=args.seed,
                   max_completion_tokens=LunaBudget.OUTPUT_LIMIT,
                   comparison=args.comparison, budget_usd=str(limit) if limit is not None else None,
                   budget_config=config.model_dump(mode="json") if config else None,
                   manifest_sha256=sha256(raw_manifest).hexdigest())
            try:
                report = run_manifest(complete, requester, trace, manifest,
                                      seed=args.seed, comparison=args.comparison,
                                      judge=judge, normalizer=normalizer,
                                      session_limits=config.session if config else None)
            except BudgetExceeded:
                record(trace, "synthetic-development", "evaluation", "budget_stop",
                       reserved_usd=str(budget.reserved if budget else sum(
                           ledger.reserved for ledger in role_budgets.values())))
                with args.trace.open(encoding="utf-8") as recorded:
                    report = partial_report(map(json.loads, recorded), manifest, args.comparison)
            if budget is not None:
                report["conservative_cost_usd"] = str(budget.reserved)
            if role_budgets:
                report["conservative_cost_usd"] = str(sum(ledger.reserved for ledger in role_budgets.values()))
                report["conservative_cost_by_role_usd"] = {
                    role: str(ledger.reserved) for role, ledger in role_budgets.items()
                }
            record(trace, "synthetic-development", "evaluation", "summary", report=report)
    except (KeyError, OSError, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False))
    if report.get("status") == "budget_stop":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
