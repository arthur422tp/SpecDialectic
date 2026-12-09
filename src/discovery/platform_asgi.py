"""FastAPI platform. JSON routes delegate to PlatformHandler.

Streamable explore commands return text/event-stream. Failures that happen
before any progress event stay JSON.
"""

import asyncio
import io
import json
from contextlib import asynccontextmanager
from ipaddress import ip_address

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from starlette.responses import Response

from .asgi_security import SECURITY_HEADERS
from .checkpointing import close_postgres_saver, platform_checkpoint_saver
from .platform_web import (
    PlatformHandler,
    PlatformRuntime,
    announce_platform,
    platform_serve_kwargs,
)
from .sse import (
    client_disconnected,
    format_sse,
    is_streamable_action,
    pull_sse,
    spawn_sse_worker,
)
from .transport import TURN_TIMEOUT_MESSAGE, TurnCancelled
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


def _timeout_response():
    body = json.dumps({"error": TURN_TIMEOUT_MESSAGE}, ensure_ascii=False).encode()
    return Response(body, status_code=504, media_type="application/json")


async def _explore_response(server, path, header_items, client, body, request):
    box = {}

    def worker(emit):
        token = action_stream_sink.set(emit)
        try:
            box["response"] = _invoke(server, "POST", path, header_items, client, body)
        except TurnCancelled:
            box["cancelled"] = True
        except Exception as exc:
            box["error"] = exc
        finally:
            action_stream_sink.reset(token)

    events, cancel = spawn_sse_worker(worker)
    first = None
    try:
        first = await pull_sse(events, request, cancel)
    except BaseException:
        cancel.set("disconnect")
        raise
    if client_disconnected(first):
        cancel.set("disconnect")
        return Response(status_code=204)
    if first is None:
        if cancel.reason == "deadline" or box.get("cancelled"):
            return _timeout_response()
        if "response" not in box:
            raise box.get("error") or RuntimeError("explore failed")
        return _sse_or_json(box["response"])

    async def generate():
        try:
            yield format_sse(*first)
            while True:
                item = await pull_sse(events, request, cancel)
                if client_disconnected(item):
                    return
                if item is None:
                    break
                yield format_sse(*item)
            if cancel.reason == "deadline" or box.get("cancelled"):
                yield format_sse("error", {"error": TURN_TIMEOUT_MESSAGE})
                return
            response = box.get("response")
            payload = _json_body(response) if response is not None else None
            if response is not None and response.status_code == 200 and isinstance(payload, dict) and "status" in payload:
                yield format_sse("done", payload)
                return
            message = payload.get("error") if isinstance(payload, dict) else None
            yield format_sse("error", {"error": message or "目前無法連線。"})
        finally:
            cancel.set("disconnect")

    return StreamingResponse(generate(), media_type="text/event-stream")


def create_platform_app(
    *, origin, model, lookup=None, strategy="b",
    trusted_proxy=None, setup_token=None, checkpointer=None, manage_checkpointer=False,
):
    server = PlatformRuntime(
        origin=origin, model=model, lookup=lookup, strategy=strategy,
        trusted_proxy=trusted_proxy, setup_token=setup_token, checkpointer=checkpointer,
    )

    @asynccontextmanager
    async def lifespan(_app):
        yield
        if manage_checkpointer and checkpointer is not None:
            close_postgres_saver(checkpointer)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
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
            return await _explore_response(server, path, header_items, client, body, request)
        return await asyncio.to_thread(
            _invoke, server, request.method, path, header_items, client, body,
        )

    app.add_api_route("/", endpoint, methods=["GET", "POST"])
    app.add_api_route("/{full_path:path}", endpoint, methods=["GET", "POST"])
    return app


def default_platform_app():
    kwargs = platform_serve_kwargs()
    announce_platform(kwargs["origin"], kwargs["setup_token"])
    checkpointer = platform_checkpoint_saver().__enter__()
    return create_platform_app(**kwargs, checkpointer=checkpointer, manage_checkpointer=True)


class _LazyApp:
    def __init__(self):
        self._app = None

    def __call__(self, scope, receive, send):
        if self._app is None:
            self._app = default_platform_app()
        return self._app(scope, receive, send)


app = _LazyApp()
