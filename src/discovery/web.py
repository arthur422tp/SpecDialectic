"""Serve the discovery pilot in a browser."""

import argparse
import hmac
import json
import os
from contextvars import ContextVar
from dataclasses import asdict
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from .asgi_security import SECURITY_HEADERS, pilot_session_cookie
from .checkpointing import pending_interrupts
from .domain import RequirementItem
from .errors import UserInputError
from .export import render_draft
from .llm import build_web_graph, get_or_build_graph
from .model_setup import environment_model, make_model, model_settings, session_strategy
from .public_lookup import startup_lookup
from .rd_review import Handoff, build_rd_reply_graph, review_text
from .runner import private_file, record, turn_fields
from .transport import turn_deadline

ASSETS = Path(__file__).resolve().parents[2] / "frontend"
ASSET_ROUTES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/rd": ("rd.html", "text/html"),
    "/rd.js": ("rd.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
MAX_BODY_BYTES = 24_000
MAX_SESSIONS = 20
SESSION_IDLE_SECONDS = 24 * 60 * 60
POST_ROUTES = ("/api/session", "/api/action", "/api/rd")
# Set only on the worker thread that is streaming a turn. Absent for JSON actions.
action_stream_sink: ContextVar = ContextVar("action_stream_sink", default=None)


def pilot_cookie_token(header):
    try:
        cookie = SimpleCookie(header or "")
    except CookieError:
        return None
    morsel = cookie.get("pilot_session")
    return morsel.value if morsel else None


def derived_lookup_offer(graph, session_id):
    for item in pending_interrupts(graph.graph, session_id):
        value = item.value
        if isinstance(value, dict) and value.get("kind") == "lookup":
            return value.get("offer")
    return None


def _pending_interrupt_kind(graph, session_id, kind):
    if getattr(graph, "_checkpointer", None) is None:
        return False
    for item in pending_interrupts(graph.graph, session_id):
        value = item.value
        if isinstance(value, dict) and value.get("kind") == kind:
            return True
    return False


class BoundedHTTPServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, address, handler, workers=16):
        self.request_slots = BoundedSemaphore(workers)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.request_slots.acquire(blocking=False):
            try:
                request.settimeout(0.1)
                body = json.dumps({"error": "請求過多，請稍後再試。"}, ensure_ascii=False).encode()
                headers = (
                    "HTTP/1.0 503 Service Unavailable\r\n"
                    "Content-Type: application/json; charset=utf-8\r\n"
                    f"Content-Length: {len(body)}\r\n"
                    "Retry-After: 1\r\nConnection: close\r\n\r\n"
                )
                request.sendall(headers.encode() + body)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.request_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.request_slots.release()


class PilotSession:
    def __init__(self, graph, trace, *, strategy="br"):
        self.graph = graph
        self.trace = trace
        self.strategy = strategy
        self.last_used = monotonic()
        self.id = uuid4().hex
        self.lock = Lock()
        self.lookup_offer = None
        self.handoff = None

    def view(self):
        snapshot = self.graph.export_snapshot(self.id)
        return {
            "status": snapshot.status,
            "revision": snapshot.revision,
            "recommendation": asdict(snapshot.recommendation) if snapshot.recommendation else None,
            "lookup_offer": self.lookup_offer,
            "handoff": ({**self.handoff.view(), "invite": f"/rd#{self.handoff.token}"}
                        if self.handoff else None),
            "messages": [
                {
                    "role": message.role, "text": message.text,
                    "public_sources": [{"title": source.title, "url": source.url}
                                       for source in message.public_sources],
                }
                for message in snapshot.messages if message.role in ("user", "assistant")
            ],
            "draft": render_draft(snapshot),
            "draft_items": [
                {
                    "category": item.category,
                    "content": item.content,
                    "stance": item.stance,
                    "verification": item.verification,
                    "verification_owner": item.verification_owner_label or item.verification_owner,
                    "decision_reason": item.decision_reason,
                }
                for item in snapshot.items if isinstance(item, RequirementItem)
            ],
        }

    def apply(self, data, *, retrieve=None):
        def turn(*args, **kwargs):
            if retrieve is not None:
                extra = dict(kwargs.get("configurable") or {})
                extra["retrieve"] = retrieve
                kwargs["configurable"] = extra
            sink = action_stream_sink.get()
            if sink is not None and kwargs.get("command", "message") == "message":
                text = args[1] if len(args) > 1 else None
                outcome = None
                for kind, payload in self.graph.stream_turn(self.id, text, **kwargs):
                    if kind == "done":
                        outcome = payload
                    elif kind in ("progress", "token") and isinstance(payload, dict):
                        sink(kind, payload)
                return outcome
            return self.graph.turn(*args, **kwargs)

        before = self.graph.export_snapshot(self.id)
        action = data.get("action")
        fields = {}
        started = monotonic()
        if action == "message":
            text = data.get("text")
            if not isinstance(text, str) or not text.strip() or len(text) > 4000:
                raise UserInputError("請輸入 1–4000 字的訊息。")
            if before.status not in ("exploring", "awaiting_confirmation"):
                raise UserInputError("請先繼續探索。")
            with turn_deadline():
                outcome = turn(self.id, text.strip())
            if len(outcome.snapshot.messages) > len(before.messages):
                fields = turn_fields(before, outcome)
            self.lookup_offer = derived_lookup_offer(self.graph, self.id)
        elif action in ("lookup", "skip_lookup"):
            offer = data.get("lookup_offer")
            if self.lookup_offer is None or offer != self.lookup_offer:
                raise UserInputError("這次搜尋邀請已失效。")
            decision = "approve" if action == "lookup" else "skip"
            with turn_deadline():
                outcome = self.graph.resume_interrupt(
                    self.id, {"decision": decision, "offer": offer},
                )
            fields = turn_fields(before, outcome)
            fields["lookup_offer"] = offer
            self.lookup_offer = derived_lookup_offer(self.graph, self.id)
        elif action == "review_decision":
            if self.handoff is None:
                raise UserInputError("目前沒有送審草稿。")
            self.handoff.decide(data.get("decision"))
            fields["decision"] = self.handoff.decision
            fields["submitted_revision"] = self.handoff.revision
        elif action == "pause":
            if before.status not in ("exploring", "awaiting_confirmation"):
                raise UserInputError("目前無法暫停。")
            outcome = turn(self.id, command="pause")
            self.lookup_offer = None
            fields = turn_fields(before, outcome)
        elif action == "resume":
            if before.status not in ("paused", "completed"):
                raise UserInputError("探索已在進行中。")
            self.graph.resume(self.id)
        elif action == "confirm":
            recommendation = before.recommendation
            if recommendation is None or data.get("recommendation") != asdict(recommendation):
                raise UserInputError("草稿已更新，請確認目前顯示的版本。")
            if _pending_interrupt_kind(self.graph, self.id, "confirm"):
                with turn_deadline():
                    self.graph.resume_interrupt(self.id, {
                        "recommendation": {
                            "turn_id": recommendation.turn_id,
                            "revision": recommendation.revision,
                        },
                    })
            else:
                self.graph.confirm(self.id, recommendation)
            self.lookup_offer = None
            fields["reviewed_turn_id"] = recommendation.turn_id
        else:
            raise UserInputError("無法辨識這個操作。")
        view = self.view()
        record(self.trace, self.id, self.strategy, action, status=view["status"],
               revision=view["revision"], elapsed_seconds=monotonic() - started, **fields)
        return view


class PilotRuntime:
    """Session maps, model, and origin shared by the stdlib server and FastAPI."""

    def __init__(self, *, model, trace_dir, origin, access_code, lookup=None, strategy="b"):
        if strategy not in ("b", "br"):
            raise ValueError("DISCOVERY_WEB_STRATEGY must be b or br")
        self.strategy = strategy
        self.model = model
        self.lookup = lookup
        self.trace_dir = trace_dir
        self.origin = origin
        self.access_code = access_code
        self.sessions = {}
        self.graphs = {}
        self.handoffs = {}
        self.rd_graph = build_rd_reply_graph(self.complete)
        self.sessions_lock = Lock()

    def reap_sessions(self):
        cutoff = monotonic() - SESSION_IDLE_SECONDS
        for session_id, session in list(self.sessions.items()):
            if session.last_used > cutoff or not session.lock.acquire(blocking=False):
                continue
            try:
                del self.sessions[session_id]
                compiled = self.graphs.get(session.strategy)
                remembered = getattr(compiled, "_sessions", None)
                if remembered is not None:
                    remembered.pop(session_id, None)
                if session.handoff:
                    self.handoffs.pop(session.handoff.token, None)
                session.trace.close()
            finally:
                session.lock.release()

    def complete(self, *args, on_delta=None):
        if self.model is None:
            raise UserInputError("請先完成模型設定。")
        from .llm import accepts_keyword

        method = self.model.complete
        if on_delta is not None and accepts_keyword(method, "on_delta"):
            return method(*args, on_delta=on_delta)
        return method(*args)

    def graph_for(self, strategy):
        return get_or_build_graph(
            self.graphs, strategy,
            lambda name: build_web_graph(name, self.complete, lookup=self.lookup),
        )

    def start_session(self, data=None):
        data = data or {}
        strategy = session_strategy(data, self.strategy)
        with self.sessions_lock:
            self.reap_sessions()
            if self.model is None:
                if self.access_code:
                    raise UserInputError("請聯絡 pilot 管理者完成模型設定。")
                self.model = make_model(model_settings(data.get("model_settings") or {}))
            if len(self.sessions) >= MAX_SESSIONS:
                raise UserInputError("測試場次已額滿。")
            session_id = uuid4().hex
            graph = self.graph_for(strategy)
            trace = open(self.trace_dir / f"{session_id}.jsonl", "x", encoding="utf-8", opener=private_file)
            session = PilotSession(graph, trace, strategy=strategy)
            session.id = session_id
            self.sessions[session_id] = session
            record(trace, session_id, strategy, "start", surface="web")
            return session

    def load_session(self, token):
        with self.sessions_lock:
            session = self.sessions.get(token) if token else None
            if session:
                session.last_used = monotonic()
            return session

    def bind_handoff(self, session, expected_revision):
        snapshot = session.graph.export_snapshot(session.id)
        if session.handoff is None:
            if not snapshot.items or expected_revision != snapshot.revision:
                raise UserInputError("請先查看目前的草稿版本。")
            handoff = Handoff.create(snapshot.revision, render_draft(snapshot), snapshot.items)
            session.handoff = handoff
            with self.sessions_lock:
                self.handoffs[handoff.token] = session
            record(session.trace, session.id, session.strategy, "handoff", submitted_revision=handoff.revision)
        return session.view()

    def perform_rd(self, data):
        token = data.get("token")
        with self.sessions_lock:
            session = self.handoffs.get(token) if isinstance(token, str) else None
            if session:
                session.last_used = monotonic()
        if session is None:
            return 404, {"error": "RD 邀請不存在或已失效。"}
        with session.lock:
            handoff = session.handoff
            action = data.get("action")
            try:
                if action == "rewrite":
                    if handoff.reply is not None:
                        raise UserInputError("這份草稿已有一筆 RD 回覆。")
                    notes = review_text(data.get("notes"))
                    with turn_deadline():
                        result = self.rd_graph.invoke({"draft": handoff.draft, "notes": notes})
                    return 200, {"draft_reply": result["reply"]}
                if action == "submit":
                    handoff.submit(data.get("notes"), data.get("reply"))
                    record(session.trace, session.id, session.strategy, "rd_reply",
                           submitted_revision=handoff.revision,
                           notes=handoff.notes, reply=handoff.reply)
                elif action != "view":
                    raise UserInputError("無法辨識這個操作。")
            except UserInputError as error:
                return 400, {"error": str(error)}
            except (ValueError, TypeError, KeyError, OSError):
                message = "目前無法整理回覆。你仍可手動編輯並送出。" if action == "rewrite" else "資料格式有誤。"
                return 400, {"error": message}
            return 200, handoff.view()

    def close_traces(self):
        for session in self.sessions.values():
            session.trace.close()


class PilotServer(BoundedHTTPServer):
    def __init__(self, address, *, model, trace_dir, origin, access_code, lookup=None, strategy="b"):
        self.runtime = PilotRuntime(
            model=model, trace_dir=trace_dir, origin=origin, access_code=access_code,
            lookup=lookup, strategy=strategy,
        )
        super().__init__(address, PilotHandler)

    def __getattr__(self, name):
        runtime = self.__dict__.get("runtime")
        if runtime is not None:
            try:
                return getattr(runtime, name)
            except AttributeError:
                pass
        raise AttributeError(name)

    def service_actions(self):
        with self.sessions_lock:
            self.reap_sessions()

    def server_close(self):
        super().server_close()
        self.runtime.close_traces()


class PilotHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def send_content(self, status, body, content_type, **headers):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, data, **headers):
        self.send_content(status, json.dumps(data, ensure_ascii=False).encode(),
                          "application/json; charset=utf-8", **headers)

    def session(self):
        return self.server.load_session(pilot_cookie_token(self.headers.get("Cookie")))

    def do_GET(self):
        if self.path in ASSET_ROUTES:
            filename, media_type = ASSET_ROUTES[self.path]
            self.send_content(200, (ASSETS / filename).read_bytes(), f"{media_type}; charset=utf-8")
            return
        if self.path != "/api/session":
            self.send_json(404, {"error": "找不到這個頁面。"})
            return
        session = self.session()
        if session is None:
            self.send_json(401, {"requires_code": bool(self.server.access_code),
                                 "needs_model": self.server.model is None and not self.server.access_code})
            return
        with session.lock:
            self.send_json(200, session.view())

    def do_POST(self):
        if self.headers.get("Origin") != self.server.origin:
            self.send_json(403, {"error": "請使用測試系統提供的網址。"})
            return
        if self.path not in POST_ROUTES:
            self.send_json(404, {"error": "找不到這個操作。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES or self.headers.get_content_type() != "application/json":
                raise UserInputError("請確認訊息長度與格式。")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise UserInputError("請確認訊息格式。")
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "請確認訊息長度與格式。"})
            return
        if self.path == "/api/rd":
            self.handle_rd(data)
            return
        session = self.session()
        try:
            if self.path == "/api/session":
                if session is None:
                    code = data.get("code", "")
                    if self.server.access_code and (
                        not isinstance(code, str)
                        or not hmac.compare_digest(code.encode(), self.server.access_code.encode())
                    ):
                        self.send_json(403, {"error": "測試代碼不正確。"})
                        return
                    session = self.server.start_session(data)
                with session.lock:
                    self.send_json(
                        200, session.view(),
                        Set_Cookie=pilot_session_cookie(
                            session.id, secure=self.server.origin.startswith("https://"),
                        ),
                    )
                return
            if session is None:
                self.send_json(401, {"error": "測試場次已失效，請重新整理頁面。"})
                return
            with session.lock:
                if data.get("action") == "handoff":
                    self.create_handoff(session, data.get("revision"))
                else:
                    self.send_json(200, session.apply(data))
        except UserInputError as error:
            self.send_json(400, {"error": str(error)})
        except (ValueError, TypeError, KeyError):
            self.send_json(400, {"error": "資料格式有誤。"})


    def create_handoff(self, session, expected_revision):
        self.send_json(200, self.server.bind_handoff(session, expected_revision))

    def handle_rd(self, data):
        status, payload = self.server.perform_rd(data)
        self.send_json(status, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--origin", help="Public HTTPS origin when using a reverse proxy")
    parser.add_argument("--trace-dir", type=Path, default=Path("discovery-traces"))
    parser.add_argument("--market-lookup", action="store_true",
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    strategy = os.getenv("DISCOVERY_WEB_STRATEGY", "b")
    lookup = startup_lookup(os.environ, "br", requested=args.market_lookup)
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    access_code = os.getenv("DISCOVERY_PILOT_CODE")
    url = urlsplit(origin)
    if args.origin and (
        not access_code or url.scheme != "https" or not url.hostname
        or url.path or url.query or url.fragment or url.username
    ):
        parser.error("--origin requires an HTTPS origin and DISCOVERY_PILOT_CODE")
    try:
        model = environment_model()
        if access_code and model is None:
            parser.error("A shared pilot requires model configuration on the host.")
        args.trace_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with PilotServer((args.bind, args.port), model=model, trace_dir=args.trace_dir,
                         origin=origin, access_code=access_code, lookup=lookup,
                         strategy=strategy) as server:
            print(f"Pilot available at {origin}", flush=True)
            server.serve_forever()
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
