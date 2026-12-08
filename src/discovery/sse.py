"""Server-Sent Event helpers for streamable discovery actions."""

import json

STREAMABLE_ACTIONS = frozenset({"message", "lookup", "skip_lookup", "confirm"})


def is_streamable_action(action: str) -> bool:
    return action in STREAMABLE_ACTIONS


def format_sse(event: str, data: dict) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n".encode()
