"""Run one in-memory discovery session and write a local JSONL trace."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from time import monotonic
from typing import TextIO
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel

from .control import SessionControlEvent
from .export import render_draft, render_transcript
from .graph import DiscoveryGraph
from .llm import ChatCompletionsModel, build_model_a, build_model_b, build_model_br
from .state import Snapshot, TurnOutcome

COMMANDS = "/pause  /stop  /resume  /confirm  /export [path.md]  /quit"
ARM_BUILDERS = {"a": build_model_a, "b": build_model_b, "br": build_model_br}


def record(trace: TextIO, session_id: str, arm: str, event: str, **fields: object) -> None:
    row = {
        "time": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "arm": arm,
        "event": event,
        **fields,
    }
    print(json.dumps(row, ensure_ascii=False), file=trace, flush=True)


def json_value(value: object) -> object:
    return value.model_dump(mode="json") if isinstance(value, BaseModel) else value


def turn_fields(before: Snapshot, outcome: TurnOutcome) -> dict:
    after = outcome.snapshot
    messages = after.messages[len(before.messages):]
    attempts = outcome.model_attempts
    return {
        "turn_id": messages[-1].turn_id,
        "messages": [asdict(message) for message in messages],
        "response": outcome.response,
        "items": [json_value(item) for item in after.items],
        "applied_operations": [json_value(op) for op in outcome.applied_operations],
        "rejected_operations": [json_value(op) for op in outcome.rejected_operations],
        "review": asdict(outcome.review) if outcome.review else None,
        "review_before_plan_failure": (
            asdict(outcome.review_before_plan_failure) if outcome.review_before_plan_failure else None
        ),
        "action": asdict(outcome.action) if outcome.action else None,
        "questions": [asdict(event) for event in after.question_events[len(before.question_events):]],
        "action_warning": outcome.action_warning,
        "control": asdict(outcome.control_event) if outcome.control_event else None,
        "error": outcome.error,
        "model_attempts": [asdict(attempt) for attempt in attempts],
        "provider_attempt_count": len(attempts),
        "public_lookup_status": outcome.public_lookup_status,
    }


def write_draft(path: Path, document: str) -> None:
    # Exclusive creation protects existing drafts, traces and configuration files.
    with open(path, "x", encoding="utf-8", opener=private_file) as destination:
        destination.write(document)


def private_file(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def run_session(
    graph: DiscoveryGraph,
    arm: str,
    session_id: str,
    trace: TextIO,
    *,
    input_stream: TextIO,
    output: TextIO,
) -> None:
    print(f"Discovery ({arm})\n{COMMANDS}", file=output)
    while True:
        if input_stream.isatty():
            print("> ", end="", file=output, flush=True)
        try:
            line = input_stream.readline()
        except KeyboardInterrupt:
            print(file=output)
            line = "/quit"
        command, _, argument = (line.strip() or ("" if line else "/quit")).partition(" ")
        if not command:
            continue

        before = graph.export_snapshot(session_id)
        fields = {}
        event = command.removeprefix("/") if command.startswith("/") else "turn"
        if event == "quit" and not argument:
            record(trace, session_id, arm, event, revision=before.revision, status=before.status)
            return
        if (event in ("pause", "stop") and not argument) or not command.startswith("/"):
            start = monotonic()
            outcome = (
                graph.turn(session_id, command=event) if event in ("pause", "stop")
                else graph.turn(session_id, line.strip())
            )
            fields = turn_fields(before, outcome)
            fields["elapsed_seconds"] = monotonic() - start
            print(outcome.response, file=output)
        elif event == "resume" and not argument:
            graph.resume(session_id)
            fields["control"] = asdict(SessionControlEvent(
                "resume", "command", draft_revision=before.revision,
            ))
            print("Discussion resumed.", file=output)
        elif event == "confirm" and not argument:
            recommendation = before.recommendation
            try:
                graph.confirm(session_id, recommendation)
            except ValueError:
                fields["error"] = "no_current_recommendation"
                print("There is no current draft recommendation to confirm.", file=output)
            else:
                fields["control"] = asdict(SessionControlEvent(
                    "confirm", "command", reviewed_turn_id=recommendation.turn_id,
                    draft_revision=recommendation.revision,
                ))
                print("Draft confirmed.", file=output)
        elif event == "export":
            path = Path(argument.strip() or "discovery-draft.md").expanduser()
            try:
                document = render_transcript(before) if arm == "a" else render_draft(before)
                write_draft(path, document)
            except OSError as error:
                fields["error"] = type(error).__name__
                print(f"Could not export the draft: {error}", file=output)
            else:
                print(f"Draft saved to {path}", file=output)
            fields["control"] = asdict(SessionControlEvent(
                "export", "command", draft_revision=before.revision,
            ))
        else:
            print(COMMANDS, file=output)
            continue

        after = graph.export_snapshot(session_id)
        record(
            trace, session_id, arm, event, before_revision=before.revision,
            revision=after.revision, status=after.status, **fields,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=ARM_BUILDERS, help="Override the exploration mode for scripted runs")
    parser.add_argument("--trace", type=Path, help="Path for a new local JSONL trace")
    args = parser.parse_args()

    session_id = uuid4().hex
    trace_path = args.trace or Path("discovery-traces") / f"{session_id}.jsonl"
    try:
        endpoint = os.getenv("DISCOVERY_MODEL_ENDPOINT")
        model_name = os.getenv("DISCOVERY_MODEL_NAME")
        api_key = os.getenv("DISCOVERY_MODEL_API_KEY")
        if sys.stdin.isatty() and not (endpoint and model_name):
            endpoint = endpoint or input("Chat Completions API URL: ").strip()
            model_name = model_name or input("Model name: ").strip()
            api_key = api_key or getpass("API key (Enter if not required): ")
        if not endpoint or not model_name:
            raise ValueError("Set the model endpoint and name for non-interactive runs.")
        if args.arm is None and sys.stdin.isatty():
            choice = input("1. Quick discovery  2. Independent review [1]: ").strip()
            if choice not in ("", "1", "2"):
                parser.error("Choose 1 or 2.")
            args.arm = "br" if choice == "2" else "b"
        args.arm = args.arm or "br"
        timeout = float(os.getenv("DISCOVERY_MODEL_TIMEOUT_SECONDS") or "20")
        model = ChatCompletionsModel(
            endpoint, model_name, api_key=api_key or None,
            timeout=timeout,
        )
    except (EOFError, KeyError, ValueError) as error:
        parser.error(f"Check .env model configuration ({error}).")

    builder = ARM_BUILDERS[args.arm]
    try:
        if args.trace is None:
            trace_path.parent.mkdir(mode=0o700, exist_ok=True)
        with open(trace_path, "x", encoding="utf-8", opener=private_file) as trace:
            record(
                trace, session_id, args.arm, "start", model=model_name,
                endpoint_host=urlsplit(endpoint).hostname, socket_timeout_seconds=timeout,
            )
            print(f"Local trace: {trace_path}")
            run_session(builder(model.complete), args.arm, session_id, trace,
                        input_stream=sys.stdin, output=sys.stdout)
    except OSError as error:
        print(f"Session stopped after a file error: {error}", file=sys.stderr)
        return 1
    return 0
