"""Server-Sent Event helpers for streamable discovery actions."""

import asyncio
import json
import threading

from .transport import TurnCancellation, turn_cancel

STREAMABLE_ACTIONS = frozenset({"message", "lookup", "skip_lookup", "confirm"})
_DISCONNECTED = object()


def is_streamable_action(action: str) -> bool:
    return action in STREAMABLE_ACTIONS


def format_sse(event: str, data: dict) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n".encode()


def spawn_sse_worker(worker):
    """Run worker(emit) off the event loop. Return (queue, cancel).

    The queue receives (event, data) pairs and then None. Disconnect or the
    turn deadline sets cancel; the worker observes it via turn_cancel.
    """
    loop = asyncio.get_running_loop()
    events = asyncio.Queue()
    cancel = TurnCancellation()

    def emit(event, data):
        if cancel.reason == "disconnect":
            return
        loop.call_soon_threadsafe(events.put_nowait, (event, data))

    def run():
        token = turn_cancel.set(cancel)
        try:
            worker(emit)
        finally:
            turn_cancel.reset(token)
            loop.call_soon_threadsafe(events.put_nowait, None)

    threading.Thread(target=run, daemon=True).start()
    return events, cancel


async def pull_sse(events, request, cancel):
    """Next queued item, or a disconnect sentinel once the client is gone."""
    while True:
        if cancel.reason == "disconnect":
            return _DISCONNECTED
        if request is not None and await request.is_disconnected():
            cancel.set("disconnect")
            return _DISCONNECTED
        try:
            return await asyncio.wait_for(events.get(), 0.2)
        except asyncio.TimeoutError:
            continue


def client_disconnected(item) -> bool:
    return item is _DISCONNECTED


async def iterate_sse(worker, request=None):
    """Run worker(emit) off the event loop and yield encoded SSE bytes.

    emit(event, data) may be called from that worker thread. Closing this
    generator, or a disconnected request, cancels the turn.
    """
    events, cancel = spawn_sse_worker(worker)
    try:
        while True:
            item = await pull_sse(events, request, cancel)
            if client_disconnected(item) or item is None:
                break
            event, data = item
            yield format_sse(event, data)
    finally:
        cancel.set("disconnect")
