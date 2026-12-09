"""FastAPI platform. JSON routes delegate to PlatformHandler; SSE comes later."""

import asyncio
import io
import json
from ipaddress import ip_address

from fastapi import FastAPI, Request
from starlette.responses import Response

from .asgi_security import SECURITY_HEADERS
from .platform_web import PlatformHandler, PlatformRuntime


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
        # Sync database and graph work stays off the event loop. SSE comes later.
        return await asyncio.to_thread(
            _invoke, server, request.method, path, list(request.headers.items()), _peer(request), body,
        )

    app.add_api_route("/", endpoint, methods=["GET", "POST"])
    app.add_api_route("/{full_path:path}", endpoint, methods=["GET", "POST"])
    return app
