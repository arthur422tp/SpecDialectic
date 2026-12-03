"""Run an A/A engineering check on a synthetic development manifest."""

import argparse
import json
import os
from hashlib import sha256
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
from time import monotonic
from typing import Literal, TextIO
from uuid import uuid4

from pydantic import Field, model_validator

from .domain import DomainType, Text
from .llm import ChatCompletionsModel, ModelCall, ModelResponse, build_model_a, error_detail
from .runner import private_file, record, turn_fields
from .state import Snapshot


FINALIZE = "Please summarize my goal, current choice and why, and what remains unknown."
SIMULATE = (
    "Act as the requester using the private persona and visible transcript. Respond "
    "naturally to the last assistant message, disclose relevant facts only, do not "
    "invent external facts, and maintain or revise choices consistently. Set "
    "stop_requested to true whenever you want the discussion to end, including "
    "when reply contains a farewell or a request to stop. For a stop, reply may "
    "be null and must not introduce new requirements. Otherwise include a reply."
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

    @model_validator(mode="after")
    def reply_or_stop(self):
        if self.reply is None and not self.stop_requested:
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
    split: Literal["synthetic-development"]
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
    case: EvaluationCase, seed: int,
) -> dict:
    order = ["A1", "A2"]
    Random(seed).shuffle(order)
    runs = {}
    for run in order:
        session_id = uuid4().hex
        graph = build_model_a(discovery)
        record(trace, session_id, run, "start", seed=seed, case_id=case.id,
               max_replies=case.max_replies)

        def support_call(stage, prompt, schema, **context):
            started = monotonic()
            usage = None
            error = None
            detail = None
            try:
                raw = support(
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
                return None
            finally:
                record(
                    trace, session_id, run, stage, error=error, error_detail=detail, usage=usage,
                    elapsed_seconds=monotonic() - started,
                )

        def send(text=None, *, stop=False):
            before = graph.export_snapshot(session_id)
            started = monotonic()
            outcome = graph.turn(session_id, command="stop") if stop else graph.turn(session_id, text)
            details = {"requester_stop_text": text} if stop else {}
            record(
                trace, session_id, run, "turn", **turn_fields(before, outcome),
                elapsed_seconds=monotonic() - started, **details,
            )
            return outcome

        outcome = send(case.initial_request)
        stop_reason = "budget"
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
            if simulated.stop_requested:
                outcome = send(simulated.reply, stop=True)
                stop_reason = "requester_stop"
                break
            outcome = send(simulated.reply)
        if stop_reason == "budget" and not outcome.error and outcome.snapshot.status == "exploring":
            outcome = send(FINALIZE)
        if outcome.error:
            stop_reason = "discovery_failure"
        elif outcome.snapshot.status == "paused":
            stop_reason = "requester_stop"

        transcript = visible(outcome.snapshot)
        scores = support_call("judge", JUDGE, Scores, transcript=transcript, targets=case.targets)
        brief = support_call("normalize", NORMALIZE, Brief, transcript=transcript)
        # A failed judge is visible in the record. Count frozen targets as unresolved.
        residual = validate_scores(scores, transcript, case.targets) if scores else len(case.targets)
        runs[run] = {
            "residual": residual,
            "judge_error": scores is None,
            "normalizer_error": brief is None,
            "stop_reason": stop_reason,
        }
        record(
            trace, session_id, run, "result", **runs[run],
            ratings=scores.model_dump(mode="json")["ratings"] if scores else None,
            brief=brief.brief if brief else None,
        )
    difference = runs["A1"]["residual"] - runs["A2"]["residual"]
    return {
        "case_id": case.id, "seed": seed, "order": order, "runs": runs,
        "aa": {"difference": difference, "mae": abs(difference), "rmse": abs(difference)},
    }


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
    manifest: DevelopmentManifest, *, seed: int,
) -> dict:
    rng = Random(seed)
    cases = list(manifest.cases)
    rng.shuffle(cases)
    pairs = [
        run_smoke(discovery, support, trace, case=case, seed=rng.randrange(2**32))
        for case in cases
    ]
    return {
        "split": manifest.split,
        "seed": seed,
        "cases": pairs,
        "aa": aggregate_aa([pair["aa"]["difference"] for pair in pairs], seed=seed),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=2)
    args = parser.parse_args()
    try:
        raw_manifest = args.manifest.read_bytes()
        manifest = DevelopmentManifest.model_validate_json(raw_manifest)
        endpoint = os.environ["DISCOVERY_MODEL_ENDPOINT"]
        model_name = os.environ["DISCOVERY_MODEL_NAME"]
        timeout = float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20")
        model = ChatCompletionsModel(
            endpoint, model_name, api_key=os.getenv("DISCOVERY_MODEL_API_KEY") or None,
            timeout=timeout,
        )
        with open(args.trace, "x", encoding="utf-8", opener=private_file) as trace:
            record(trace, "synthetic-aa", "evaluation", "configuration",
                   model=model_name, socket_timeout_seconds=timeout, seed=args.seed,
                   manifest_sha256=sha256(raw_manifest).hexdigest())
            report = run_manifest(model.complete, model.complete, trace, manifest, seed=args.seed)
            record(trace, "synthetic-aa", "evaluation", "summary", report=report)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
