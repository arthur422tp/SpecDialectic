"""Server-Sent Event helpers for streamable discovery actions."""

import asyncio
import json
import threading

STREAMABLE_ACTIONS = frozenset({"message", "lookup", "skip_lookup", "confirm"})


def is_streamable_action(action: str) -> bool:
    return action in STREAMABLE_ACTIONS


def format_sse(event: str, data: dict) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n".encode()


async def iterate_sse(worker):
    """Run worker(emit) off the event loop and yield encoded SSE bytes.

    emit(event, data) may be called from that worker thread. The generator
    finishes after worker returns.
    """
    loop = asyncio.get_running_loop()
    events = asyncio.Queue()

    def emit(event, data):
        loop.call_soon_threadsafe(events.put_nowait, (event, data))

    def run():
        try:
            worker(emit)
        finally:
            loop.call_soon_threadsafe(events.put_nowait, None)

    threading.Thread(target=run, daemon=True).start()
    while True:
        item = await events.get()
        if item is None:
            break
        event, data = item
        yield format_sse(event, data)
