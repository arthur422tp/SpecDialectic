"""FastAPI pilot. Streamable actions return SSE; everything else stays JSON."""

import asyncio
import hmac
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from starlette.responses import JSONResponse, Response

from .asgi_security import SECURITY_HEADERS, origin_matches, pilot_session_cookie
from .errors import UserInputError
from .model_setup import environment_model
from .public_lookup import startup_lookup
from .sse import is_streamable_action, iterate_sse
from .web import (
    ASSET_ROUTES,
    ASSETS,
    MAX_BODY_BYTES,
    POST_ROUTES,
    PilotRuntime,
    action_stream_sink,
    pilot_cookie_token,
)


class PilotJSONResponse(JSONResponse):
    media_type = "application/json; charset=utf-8"

    def render(self, content) -> bytes:
        return json.dumps(content, ensure_ascii=False).encode("utf-8")


def _json(status, data, *, cookie=None):
    headers = {"set-cookie": cookie} if cookie else None
    return PilotJSONResponse(data, status_code=status, headers=headers)


def _json_content_type(value):
    if not value:
        return False
    return value.split(";", 1)[0].strip().lower() == "application/json"


def _parse_body(raw, content_type):
    if not 0 < len(raw) <= MAX_BODY_BYTES or not _json_content_type(content_type):
        raise UserInputError("請確認訊息長度與格式。")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise UserInputError("請確認訊息格式。")
    return data


def _streamable_body(raw, content_type):
    if not _json_content_type(content_type):
        return False
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError):
        return False
    action = data.get("action") if isinstance(data, dict) else None
    return isinstance(action, str) and is_streamable_action(action)


def _pilot_action_events(session, data):
    def worker(emit):
        def sink(kind, payload):
            if kind in ("progress", "token") and isinstance(payload, dict):
                emit(kind, payload)

        token = action_stream_sink.set(sink)
        try:
            with session.lock:
                view = session.apply(data)
            emit("done", view)
        except UserInputError as error:
            emit("error", {"error": str(error)})
        except (ValueError, TypeError, KeyError):
            emit("error", {"error": "資料格式有誤。"})
        except Exception:
            emit("error", {"error": "目前無法完成這一步。"})
        finally:
            action_stream_sink.reset(token)

    return iterate_sse(worker)


def pilot_get(runtime, path, token):
    if path in ASSET_ROUTES:
        filename, media_type = ASSET_ROUTES[path]
        body = (ASSETS / filename).read_bytes()
        return Response(body, media_type=f"{media_type}; charset=utf-8")
    if path != "/api/session":
        return _json(404, {"error": "找不到這個頁面。"})
    session = runtime.load_session(token)
    if session is None:
        return _json(401, {
            "requires_code": bool(runtime.access_code),
            "needs_model": runtime.model is None and not runtime.access_code,
        })
    with session.lock:
        return _json(200, session.view())


def pilot_post(runtime, path, raw, content_type, origin, token):
    if not origin_matches(origin, runtime.origin):
        return _json(403, {"error": "請使用測試系統提供的網址。"})
    if path not in POST_ROUTES:
        return _json(404, {"error": "找不到這個操作。"})
    try:
        data = _parse_body(raw, content_type)
    except (ValueError, RecursionError):
        return _json(400, {"error": "請確認訊息長度與格式。"})
    if path == "/api/rd":
        status, payload = runtime.perform_rd(data)
        return _json(status, payload)
    session = runtime.load_session(token)
    try:
        if path == "/api/session":
            if session is None:
                code = data.get("code", "")
                if runtime.access_code and (
                    not isinstance(code, str)
                    or not hmac.compare_digest(code.encode(), runtime.access_code.encode())
                ):
                    return _json(403, {"error": "測試代碼不正確。"})
                session = runtime.start_session(data)
            cookie = pilot_session_cookie(session.id, secure=runtime.origin.startswith("https://"))
            with session.lock:
                return _json(200, session.view(), cookie=cookie)
        if session is None:
            return _json(401, {"error": "測試場次已失效，請重新整理頁面。"})
        with session.lock:
            if data.get("action") == "handoff":
                view = runtime.bind_handoff(session, data.get("revision"))
            else:
                view = session.apply(data)
            return _json(200, view)
    except UserInputError as error:
        return _json(400, {"error": str(error)})
    except (ValueError, TypeError, KeyError):
        return _json(400, {"error": "資料格式有誤。"})


def create_pilot_app(*, model, trace_dir, origin, access_code, lookup, strategy):
    runtime = PilotRuntime(
        model=model, trace_dir=trace_dir, origin=origin, access_code=access_code,
        lookup=lookup, strategy=strategy,
    )

    @asynccontextmanager
    async def lifespan(app):
        yield
        app.state.runtime.close_traces()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.runtime = runtime

    @app.middleware("http")
    async def security_headers(request, call_next):
        with runtime.sessions_lock:
            runtime.reap_sessions()
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        return response

    def token_of(request: Request):
        return pilot_cookie_token(request.headers.get("cookie"))

    @app.get("/")
    @app.get("/app.js")
    @app.get("/style.css")
    @app.get("/rd")
    @app.get("/rd.js")
    @app.get("/api/session")
    def get_pilot(request: Request):
        return pilot_get(runtime, request.url.path, token_of(request))

    @app.post("/api/session")
    @app.post("/api/action")
    @app.post("/api/rd")
    async def post_pilot(request: Request):
        # Sync session work stays off the event loop. Streamable actions push
        # progress from that worker via stream_turn, then a done view.
        raw = await request.body()
        path = request.url.path
        content_type = request.headers.get("content-type")
        origin = request.headers.get("origin")
        token = token_of(request)
        if path == "/api/action" and _streamable_body(raw, content_type):
            if not origin_matches(origin, runtime.origin):
                return _json(403, {"error": "請使用測試系統提供的網址。"})
            try:
                data = _parse_body(raw, content_type)
            except (ValueError, RecursionError, UserInputError):
                return _json(400, {"error": "請確認訊息長度與格式。"})
            session = await asyncio.to_thread(runtime.load_session, token)
            if session is None:
                return _json(401, {"error": "測試場次已失效，請重新整理頁面。"})
            return StreamingResponse(
                _pilot_action_events(session, data),
                media_type="text/event-stream",
            )
        return await asyncio.to_thread(
            pilot_post, runtime, path, raw, content_type, origin, token,
        )

    @app.api_route("/{full_path:path}", methods=["GET", "POST"])
    def missing(request: Request):
        if request.method == "POST":
            return pilot_post(runtime, request.url.path, b"", None, request.headers.get("origin"), None)
        return pilot_get(runtime, request.url.path, token_of(request))

    return app


def default_pilot_app():
    trace_dir = Path("discovery-traces")
    trace_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    access_code = os.getenv("DISCOVERY_PILOT_CODE")
    model = environment_model()
    if access_code and model is None:
        raise RuntimeError("A shared pilot requires model configuration on the host.")
    return create_pilot_app(
        model=model,
        trace_dir=trace_dir,
        origin="http://127.0.0.1:8765",
        access_code=access_code,
        lookup=startup_lookup(os.environ, "br", requested=False),
        strategy=os.getenv("DISCOVERY_WEB_STRATEGY", "b"),
    )


class _LazyApp:
    def __init__(self):
        self._app = None

    def __call__(self, scope, receive, send):
        if self._app is None:
            self._app = default_pilot_app()
        return self._app(scope, receive, send)


app = _LazyApp()
