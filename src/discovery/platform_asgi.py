"""FastAPI platform. JSON routes delegate to PlatformHandler.

Streamable explore commands return text/event-stream. Failures that happen
before any progress event stay JSON.
"""

import asyncio
import io
import json
import threading
from ipaddress import ip_address

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from starlette.responses import Response

from .asgi_security import SECURITY_HEADERS
from .platform_web import PlatformHandler, PlatformRuntime
from .sse import format_sse, is_streamable_action
from .web import action_stream_sink


class _Headers:
    def __init__(self, raw):
        self._raw = {str(key).lower(): value for key, value in raw}

    def get(self, name, default=None):
        value = self._raw.get(name.lower())
        return default if value is None else value

    def get_content_type(self):
        value = self.get("content-type")
        if value is None:
            return "text/plain"
        return value.split(";", 1)[0].strip().lower()


class _PlatformCall(PlatformHandler):
    """Run the stdlib handler methods without binding a socket."""

    def __init__(self, server, path, headers, client, body):
        self.server = server
        self.path = path
        self.headers = headers
        self.client_address = client
        self.rfile = io.BytesIO(body)
        self.status = 500
        self.payload = b""
        self.content_type = "application/json; charset=utf-8"
        self.extra_headers = {}

    def send_content(self, status, body, content_type, **headers):
        self.status = status
        self.payload = body
        self.content_type = content_type
        self.extra_headers = headers

    def send_json(self, status, data, **headers):
        encoded = json.dumps(data, ensure_ascii=False).encode()
        self.send_content(status, encoded, "application/json; charset=utf-8", **headers)

    def log_message(self, fmt, *args):
        return


def _peer(request):
    if request.client is None:
        return ("127.0.0.1", 0)
    host, port = request.client.host, request.client.port or 0
    try:
        ip_address(host)
    except ValueError:
        # Starlette's TestClient uses the hostname "testclient".
        host = "127.0.0.1"
    return (host, port)


def _invoke(server, method, path, header_items, client, body):
    call = _PlatformCall(server, path, _Headers(header_items), client, body)
    if method == "GET":
        call.do_GET()
    elif method == "POST":
        call.do_POST()
    else:
        call.send_json(404, {"error": "找不到操作。"})
    headers = {name.replace("_", "-"): value for name, value in call.extra_headers.items()}
    headers["content-type"] = call.content_type
    for name, value in SECURITY_HEADERS.items():
        headers.setdefault(name, value)
    return Response(call.payload, status_code=call.status, headers=headers)


def _json_body(response):
    try:
        data = json.loads(response.body)
    except (ValueError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def _streamable_explore(body):
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        return False
    if not isinstance(data, dict) or data.get("action") != "explore":
        return False
    command = data.get("command")
    if not isinstance(command, dict):
        return False
    action = command.get("action")
    return isinstance(action, str) and is_streamable_action(action)


def _sse_or_json(response):
    payload = _json_body(response)
    if response.status_code == 200 and isinstance(payload, dict) and "status" in payload:
        async def generate():
            yield format_sse("done", payload)
        return StreamingResponse(generate(), media_type="text/event-stream")
    return response


async def _explore_response(server, path, header_items, client, body):
    loop = asyncio.get_running_loop()
    events = asyncio.Queue()
    box = {}

    def emit(kind, payload):
        if kind in ("progress", "token") and isinstance(payload, dict):
            loop.call_soon_threadsafe(events.put_nowait, (kind, payload))

    def worker():
        token = action_stream_sink.set(emit)
        try:
            box["response"] = _invoke(server, "POST", path, header_items, client, body)
        except Exception as exc:
            box["error"] = exc
        finally:
            action_stream_sink.reset(token)
            loop.call_soon_threadsafe(events.put_nowait, None)

    threading.Thread(target=worker, daemon=True).start()
    first = await events.get()
    if first is None:
        if "response" not in box:
            raise box.get("error") or RuntimeError("explore failed")
        return _sse_or_json(box["response"])

    async def generate():
        yield format_sse(*first)
        while True:
            item = await events.get()
            if item is None:
                break
            yield format_sse(*item)
        response = box.get("response")
        payload = _json_body(response) if response is not None else None
        if response is not None and response.status_code == 200 and isinstance(payload, dict) and "status" in payload:
            yield format_sse("done", payload)
            return
        message = payload.get("error") if isinstance(payload, dict) else None
        yield format_sse("error", {"error": message or "目前無法連線。"})

    return StreamingResponse(generate(), media_type="text/event-stream")


def create_platform_app(
    *, origin, model, lookup=None, strategy="b",
    trusted_proxy=None, setup_token=None, checkpointer=None,
):
    server = PlatformRuntime(
        origin=origin, model=model, lookup=lookup, strategy=strategy,
        trusted_proxy=trusted_proxy, setup_token=setup_token, checkpointer=checkpointer,
    )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.server = server

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        return response

    async def endpoint(request: Request):
        body = await request.body()
        path = request.url.path
        if request.url.query:
            path = f"{path}?{request.url.query}"
        header_items = list(request.headers.items())
        client = _peer(request)
        # Sync database and graph work stays off the event loop.
        if request.method == "POST" and _streamable_explore(body):
            return await _explore_response(server, path, header_items, client, body)
        return await asyncio.to_thread(
            _invoke, server, request.method, path, header_items, client, body,
        )

    app.add_api_route("/", endpoint, methods=["GET", "POST"])
    app.add_api_route("/{full_path:path}", endpoint, methods=["GET", "POST"])
    return app
