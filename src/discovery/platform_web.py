"""Authenticated, PostgreSQL-backed multi-project discovery platform."""

import hmac
import io
import json
import logging
import os
import re
import secrets
from contextlib import contextmanager
from dataclasses import replace
from http.cookies import CookieError, SimpleCookie
from ipaddress import ip_address
from threading import BoundedSemaphore, Lock, RLock, Thread
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout

from .checkpointing import discard_stale_thread, platform_checkpoint_saver
from .errors import UserInputError
from .export import render_draft
from .llm import build_web_graph, get_or_build_graph
from .model_setup import environment_model, make_model, model_settings, session_strategy
from .platform_db import (
    connect,
    password_hash,
    password_needs_rehash,
    reserve_login_attempt,
    token_digest,
    validate_password,
    verify_password,
)
from .public_lookup import startup_lookup
from .rd_review import Handoff, build_rd_reply_graph, review_text
from .session_persistence import (
    SESSION,
    STATE_SCHEMA_VERSION,
    UnsupportedStateSchema,
    fetch_item_rows,
    fetch_message_rows,
    fetch_question_event_rows,
    hydrate_session,
    insert_messages,
    insert_question_events,
    new_messages,
    new_question_events,
    require_state_schema,
    session_state_for_persist,
    sync_items,
)
from .settings_crypto import decrypt_model_settings, encrypt_model_settings
from .state import Session
from .transport import turn_deadline
from .web import (
    ASSETS,
    MAX_BODY_BYTES,
    BoundedHTTPServer,
    PilotHandler,
    PilotSession,
    derived_lookup_offer,
)
from .wiki import daily_wiki, okf_bundle, session_wiki

DUMMY_PASSWORD_HASH = password_hash(secrets.token_hex(32))


def restore_state(row, message_rows=(), question_event_rows=(), item_rows=()):
    require_state_schema(row)
    session = SESSION.validate_python(row["state"]) if row["state"] is not None else Session()
    # Ignore residual jsonb messages/events/typed items; table rows win.
    # String notes in snapshot.items remain and append after typed hydrate.
    notes = tuple(item for item in session.snapshot.items if isinstance(item, str))
    session = replace(
        session,
        snapshot=replace(
            session.snapshot,
            messages=(),
            question_events=(),
            items=notes,
        ),
    )
    return hydrate_session(session, message_rows, question_event_rows, item_rows)


def load_session(db, row):
    return restore_state(
        row,
        fetch_message_rows(db, row["id"]),
        fetch_question_event_rows(db, row["id"]),
        fetch_item_rows(db, row["id"]),
    )


def map_persistence_error(error):
    if isinstance(error, UnsupportedStateSchema):
        return 400, {"error": error.user_message}
    raise error


class PlatformRuntime:
    """Shared platform state for the stdlib server and the FastAPI app."""

    def __init__(
        self, *, origin, model, lookup=None, strategy="b",
        trusted_proxy=None, setup_token=None, checkpointer=None,
    ):
        if strategy not in ("b", "br"):
            raise ValueError("DISCOVERY_WEB_STRATEGY must be b or br")
        self.strategy = strategy
        self.trusted_proxy = ip_address(trusted_proxy) if trusted_proxy else None
        self.login_slots = BoundedSemaphore(2)
        self.model_slots = BoundedSemaphore(8)
        self.origin = origin
        self.model = model
        self.lookup = lookup
        self.checkpointer = checkpointer
        self.graphs = {}
        self.session_graph_locks = {}
        self._session_graph_locks_guard = Lock()
        self.setup_token = setup_token
        self.rd_graph = build_rd_reply_graph(self.complete)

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
            lambda name: build_web_graph(
                name, self.complete, lookup=self.lookup, configurable_retrieve=True,
                checkpointer=self.checkpointer,
            ),
        )

    def lock_for_session(self, session_id):
        key = str(session_id)
        with self._session_graph_locks_guard:
            lock = self.session_graph_locks.get(key)
            if lock is None:
                lock = RLock()
                self.session_graph_locks[key] = lock
            return lock


class PlatformServer(PlatformRuntime, BoundedHTTPServer):
    def __init__(self, address, **kwargs):
        PlatformRuntime.__init__(self, **kwargs)
        BoundedHTTPServer.__init__(self, address, PlatformHandler)


class HealthHandler(PilotHandler):
    def do_GET(self):
        if self.path.split("?", 1)[0] != "/healthz":
            self.send_json(404, {"error": "找不到頁面。"})
            return
        try:
            with connect() as db:
                db.execute("SELECT 1 FROM login_limits LIMIT 0")
        except (psycopg.Error, PoolTimeout):
            self.send_json(503, {"ok": False})
        else:
            self.send_json(200, {"ok": True})

    def do_POST(self):
        self.send_json(404, {"error": "找不到操作。"})


@contextmanager
def platform_health_server(port):
    with BoundedHTTPServer(("127.0.0.1", port), HealthHandler, workers=2) as server:
        worker = Thread(target=server.serve_forever, name="platform-health")
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


class PlatformHandler(HealthHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            super().do_GET()
            return
        pages = {
            "/": ("platform.html", "text/html"), "/platform.js": ("platform.js", "text/javascript"),
            "/explore": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
            "/rd": ("rd.html", "text/html"), "/rd.js": ("rd.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        if path == "/api/setup":
            self.send_json(200, {"needs_model": self.server.model is None,
                                 "setup_available": self.server.setup_token is not None})
            return
        if path != "/api/platform":
            if path not in pages:
                self.send_json(404, {"error": "找不到頁面。"})
                return
            filename, media_type = pages[path]
            self.send_content(200, (ASSETS / filename).read_bytes(), f"{media_type}; charset=utf-8")
            return
        self.dispatch("home", {})

    def do_POST(self):
        if self.headers.get("Origin") != self.server.origin:
            self.send_json(403, {"error": "請使用平台提供的網址。"})
            return
        if self.path not in ("/api/platform", "/api/setup"):
            self.send_json(404, {"error": "找不到操作。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES or self.headers.get_content_type() != "application/json":
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "請確認格式。"})
            return
        if self.path == "/api/setup":
            self.setup_model(data)
            return
        self.dispatch(data.get("action"), data)

    def setup_model(self, data):
        token = data.get("setup_token")
        expected = self.server.setup_token
        if not expected or not isinstance(token, str) or not hmac.compare_digest(token.encode(), expected.encode()):
            self.send_json(403, {"error": "設定代碼無效。"})
            return
        try:
            settings = model_settings(data)
            model = make_model(settings)
            stored = encrypt_model_settings(settings)
            with connect() as db:
                saved = db.execute(
                    """INSERT INTO platform_model_settings (settings) VALUES (%s)
                       ON CONFLICT (singleton) DO NOTHING RETURNING singleton""", (Jsonb(stored),),
                ).fetchone()
        except UserInputError as error:
            self.send_json(400, {"error": str(error)})
            return
        except (psycopg.Error, PoolTimeout):
            self.send_json(503, {"error": "暫時無法儲存設定，請稍後再試。"})
            return
        if saved is None:
            self.send_json(409, {"error": "模型已設定，請重新整理頁面。"})
            return
        self.server.model = model
        self.server.setup_token = None
        self.send_json(200, {"ok": True})


    def login_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("platform_login")
        except CookieError:
            return ""
        return cookie.value if cookie and len(cookie.value) <= 100 else ""

    def client_ip(self):
        peer = ip_address(self.client_address[0])
        if peer == self.server.trusted_proxy:
            try:
                return str(ip_address(self.headers.get("X-Real-IP", "")))
            except ValueError:
                pass
        return str(peer)

    def dispatch(self, action, data):
        slots = {"login": self.server.login_slots, "explore": self.server.model_slots,
                 "rd_rewrite": self.server.model_slots}
        if not isinstance(action, str):
            self.send_json(400, {"error": "資料格式有誤。"})
            return
        limit = slots.get(action)
        if limit is None:
            self.dispatch_request(action, data)
            return
        if not limit.acquire(blocking=False):
            status = 429 if action == "login" else 503
            self.send_json(status, {"error": "請求過多，請稍後再試。"}, Retry_After="1")
            return
        try:
            self.dispatch_request(action, data)
        finally:
            limit.release()

    def dispatch_request(self, action, data):
        try:
            with connect() as db:
                status, payload, headers = self.perform(db, action, data)
            if isinstance(payload, bytes):
                self.send_content(status, payload, "application/zip", **headers)
            else:
                self.send_json(status, payload, **headers)
        except UserInputError as error:
            self.send_json(400, {"error": str(error)})
        except UnsupportedStateSchema as error:
            status, payload = map_persistence_error(error)
            self.send_json(status, payload)
        except (ValueError, TypeError, KeyError):
            self.send_json(400, {"error": "資料格式有誤。"})
        except psycopg.errors.LockNotAvailable:
            self.send_json(409, {"error": "場次正在處理另一個操作，請稍後再試。"})
        except psycopg.IntegrityError:
            self.send_json(409, {"error": "資料重複或成員資格已變更。"})
        except (psycopg.Error, PoolTimeout):
            self.send_json(503, {"error": "資料庫暫時無法處理，請稍後再試。"})

    def perform(self, db, action, data):
        secure = "; Secure" if self.server.origin.startswith("https://") else ""
        cookie = f"; Path=/; HttpOnly; SameSite=Strict{secure}"
        token_hash = token_digest(self.login_token())
        if action == "login":
            email, password = data.get("email"), data.get("password")
            if not isinstance(email, str) or not isinstance(password, str) or len(email) > 254 or len(password) > 256 or "\x00" in email:
                return 401, {"error": "帳號或密碼不正確。"}, {}
            email = email.strip().lower()
            if not reserve_login_attempt(db, self.client_ip(), email):
                return 429, {"error": "登入請求過多，請稍後再試。"}, {"Retry_After": "300"}
            account = db.execute(
                "SELECT id, email, password_hash, disabled_at FROM accounts WHERE email = %s",
                (email,),
            ).fetchone()
            encoded = account["password_hash"] if account else DUMMY_PASSWORD_HASH
            valid = verify_password(password, encoded)
            if account and password_needs_rehash(encoded):
                verify_password(password, DUMMY_PASSWORD_HASH)
            if not account or not valid or account["disabled_at"] is not None:
                return 401, {"error": "帳號或密碼不正確。"}, {}
            if password_needs_rehash(account["password_hash"]):
                updated = db.execute(
                    """UPDATE accounts SET password_hash = %s
                       WHERE id = %s AND password_hash = %s AND disabled_at IS NULL""",
                    (password_hash(password), account["id"], account["password_hash"]),
                )
                if updated.rowcount == 0:
                    return 401, {"error": "帳號或密碼不正確。"}, {}
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM login_sessions WHERE token_hash = %s OR expires_at <= now()", (token_hash,))
            db.execute("INSERT INTO login_sessions (token_hash, account_id) VALUES (%s, %s)",
                       (token_digest(token), account["id"]))
            return 200, {"ok": True}, {"Set_Cookie": f"platform_login={token}; Max-Age=604800{cookie}"}
        account = db.execute(
            """SELECT a.id, a.email FROM login_sessions l JOIN accounts a ON a.id = l.account_id
               WHERE l.token_hash = %s AND l.expires_at > now() AND a.disabled_at IS NULL""",
            (token_hash,),
        ).fetchone()
        if not account:
            return 401, {"error": "請先登入。"}, {}
        user = account["id"]
        if action == "logout_all":
            db.execute("DELETE FROM login_sessions WHERE account_id = %s", (user,))
            return 200, {"ok": True}, {"Set_Cookie": f"platform_login=; Max-Age=0{cookie}"}
        if action == "change_password":
            current, new = data.get("current_password"), data.get("new_password")
            if not isinstance(current, str) or not isinstance(new, str):
                return 400, {"error": "資料格式有誤。"}, {}
            row = db.execute("SELECT password_hash FROM accounts WHERE id = %s", (user,)).fetchone()
            if row is None or not verify_password(current, row["password_hash"]):
                return 401, {"error": "帳號或密碼不正確。"}, {}
            try:
                validate_password(new)
            except ValueError:
                return 400, {"error": "密碼須為 12–256 字元。"}, {}
            updated = db.execute(
                "UPDATE accounts SET password_hash = %s WHERE id = %s AND password_hash = %s",
                (password_hash(new), user, row["password_hash"]),
            )
            if updated.rowcount == 0:
                return 401, {"error": "帳號或密碼不正確。"}, {}
            db.execute("DELETE FROM login_sessions WHERE account_id = %s", (user,))
            return 200, {"ok": True}, {"Set_Cookie": f"platform_login=; Max-Age=0{cookie}"}
        if action == "logout":
            db.execute("DELETE FROM login_sessions WHERE token_hash = %s", (token_hash,))
            return 200, {"ok": True}, {"Set_Cookie": f"platform_login=; Max-Age=0{cookie}"}
        if action == "home":
            return 200, self.home(db, account), {}
        if action == "create_project":
            self.create_project(db, user, data)
            return 200, self.home(db, account), {}
        if action == "create_session":
            return 200, self.create_session(db, user, data), {}
        if action in ("wiki_view", "wiki_download", "wiki_save") and data.get("scope") != "session":
            return self.shared_wiki(db, user, action, data)
        session_id = UUID(str(data.get("id")))
        # In-memory graph lock stays across explore. The row lock does not:
        # explore reads without FOR UPDATE and writes with state_version CAS.
        graph_lock = (
            self.server.lock_for_session(session_id)
            if action in ("view", "explore", "handoff") else None
        )
        if graph_lock is not None:
            graph_lock.acquire()
        try:
            if action == "explore":
                acquired = db.execute(
                    "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS acquired",
                    (str(session_id),),
                ).fetchone()
                if not acquired["acquired"]:
                    return 409, {"error": "場次正在處理另一個操作，請稍後再試。"}, {}
            lock = " FOR UPDATE OF s NOWAIT" if action in ("handoff", "rd_submit") else ""
            row = db.execute(
                """SELECT s.* FROM discovery_sessions s JOIN project_members m
                   ON (m.project_id, m.account_id) = (s.project_id, %s)
                   WHERE s.id = %s AND %s IN (s.requester_id, s.rd_id)""" + lock,
                (user, session_id, user),
            ).fetchone()
            if row is None:
                return 404, {"error": "找不到這個場次。"}, {}
            return self.session_action(db, row, user, action, data)
        finally:
            if graph_lock is not None:
                graph_lock.release()

    def home(self, db, account):
        user = account["id"]
        workspaces = db.execute(
            """SELECT w.id::text, w.name FROM workspaces w JOIN workspace_members m
               ON m.workspace_id = w.id WHERE m.account_id = %s ORDER BY w.name""", (user,),
        ).fetchall()
        projects = db.execute(
            """SELECT p.id::text, p.workspace_id::text, p.name FROM projects p JOIN project_members m
               ON m.project_id = p.id WHERE m.account_id = %s ORDER BY p.name""", (user,),
        ).fetchall()
        peers = db.execute(
            """SELECT m.project_id::text, a.email FROM project_members m JOIN accounts a ON a.id = m.account_id
               WHERE m.account_id <> %s AND EXISTS (SELECT 1 FROM project_members own
               WHERE own.project_id = m.project_id AND own.account_id = %s) ORDER BY a.email""",
            (user, user),
        ).fetchall()
        sessions = db.execute(
            """SELECT s.id::text, s.project_id::text, s.title,
                      CASE WHEN s.requester_id = %s THEN 'requester' ELSE 'rd' END AS role,
                      h.session_id IS NOT NULL AS submitted
               FROM discovery_sessions s
               JOIN project_members m ON (m.project_id, m.account_id) = (s.project_id, %s)
               LEFT JOIN handoffs h ON h.session_id = s.id
               WHERE %s IN (s.requester_id, s.rd_id) ORDER BY s.updated_at DESC""", (user, user, user),
        ).fetchall()
        return {"email": account["email"], "workspaces": workspaces, "projects": projects,
                "peers": peers, "sessions": sessions}

    def create_project(self, db, user, data):
        workspace = UUID(str(data.get("workspace_id")))
        peer = db.execute(
            """SELECT a.id FROM accounts a JOIN workspace_members m ON m.account_id = a.id
               WHERE a.email = %s AND m.workspace_id = %s AND EXISTS (
                 SELECT 1 FROM workspace_members own WHERE own.workspace_id = %s AND own.account_id = %s
               )""", (review_text(data.get("rd_email")).lower(), workspace, workspace, user),
        ).fetchone()
        if not peer or peer["id"] == user:
            raise UserInputError("請指定同一工作區的另一位成員。")
        project = uuid4()
        db.execute("INSERT INTO projects (id, workspace_id, name, created_by) VALUES (%s, %s, %s, %s)",
                   (project, workspace, review_text(data.get("name")), user))
        db.execute("INSERT INTO project_members VALUES (%s, %s, %s), (%s, %s, %s)",
                   (project, workspace, user, project, workspace, peer["id"]))

    def create_session(self, db, user, data):
        project = UUID(str(data.get("project_id")))
        session_id = uuid4()
        inserted = db.execute(
            """INSERT INTO discovery_sessions (
                 id, project_id, requester_id, rd_id, title, strategy, state_schema_version
               )
               SELECT %s, m.project_id, %s, m.account_id, %s, %s, %s
               FROM project_members m JOIN accounts a ON a.id = m.account_id
               WHERE m.project_id = %s AND a.email = %s AND m.account_id <> %s AND EXISTS (
                 SELECT 1 FROM project_members own WHERE own.project_id = m.project_id AND own.account_id = %s
               ) RETURNING id""",
            (
                session_id,
                user,
                review_text(data.get("title")),
                session_strategy(data, self.server.strategy),
                STATE_SCHEMA_VERSION,
                project,
                review_text(data.get("rd_email")).lower(),
                user,
                user,
            ),
        ).fetchone()
        if not inserted:
            raise UserInputError("請選擇你所屬的專案與另一位專案成員。")
        return {"id": str(session_id)}

    def shared_wiki(self, db, user, action, data):
        scope = data.get("scope")
        scope_id = UUID(str(data.get("id")))
        if scope == "workspace":
            table, key = "workspace_wiki", "workspace_id"
            record = db.execute(
                """SELECT w.name, m.is_admin AS can_edit FROM workspaces w JOIN workspace_members m
                   ON m.workspace_id = w.id WHERE w.id = %s AND m.account_id = %s FOR UPDATE OF w""",
                (scope_id, user),
            ).fetchone()
        elif scope == "project":
            table, key = "project_wiki", "project_id"
            record = db.execute(
                """SELECT p.name, p.created_by = %s AS can_edit FROM projects p JOIN project_members m
                   ON m.project_id = p.id WHERE p.id = %s AND m.account_id = %s FOR UPDATE OF p""",
                (user, scope_id, user),
            ).fetchone()
        else:
            raise UserInputError("無法辨識知識庫範圍。")
        if record is None:
            return 404, {"error": "找不到這個知識庫。"}, {}
        # Identifiers come only from the two branches above.
        stored = db.execute(f"SELECT revision, body FROM {table} WHERE {key} = %s", (scope_id,)).fetchone()
        revision, body = (stored["revision"], stored["body"]) if stored else (0, "")
        if action == "wiki_save":
            if not record["can_edit"]:
                return 403, {"error": "只有這個範圍的管理者可發布規則。"}, {}
            updated = data.get("body")
            if not isinstance(updated, str) or len(updated) > 6000:
                raise UserInputError("規則內容最多 6000 字。")
            if data.get("revision") != revision:
                return 409, {"error": "知識庫已更新，請重新開啟後再編輯。"}, {}
            revision += 1
            body = updated.strip()
            db.execute(
                f"""INSERT INTO {table} ({key}, revision, body, updated_by) VALUES (%s, %s, %s, %s)
                    ON CONFLICT ({key}) DO UPDATE SET revision = EXCLUDED.revision,
                    body = EXCLUDED.body, updated_by = EXCLUDED.updated_by, updated_at = now()""",
                (scope_id, revision, body, user),
            )
        if action == "wiki_download":
            return self.download_wiki(record["name"], {"rules.md": ("Playbook", "共用規則", body)})
        return 200, {"revision": revision, "body": body, "can_edit": bool(record["can_edit"])}, {}

    @staticmethod
    def download_wiki(title, concepts):
        return 200, okf_bundle(title, concepts), {"Content_Disposition": 'attachment; filename="wiki-okf.zip"'}

    @staticmethod
    def record_wiki(db, session_id, revision, event_type, body):
        db.execute(
            """INSERT INTO session_wiki_entries (session_id, draft_revision, event_type, body)
               VALUES (%s, %s, %s, %s)""",
            (session_id, revision, event_type, body),
        )

    @staticmethod
    def wiki_entries(db, session_id, submitted_at=None):
        return db.execute(
            """SELECT record_date, recorded_at, draft_revision, event_type, body
               FROM session_wiki_entries WHERE session_id = %s AND (
                 %s::timestamptz IS NULL OR event_type <> 'draft' OR recorded_at <= %s
               ) ORDER BY record_date, id""", (session_id, submitted_at, submitted_at),
        ).fetchall()

    def retrieve_knowledge(self, db, row, text):
        shared = db.execute(
            """SELECT pw.body AS project, ww.body AS workspace FROM projects p
               LEFT JOIN project_wiki pw ON pw.project_id = p.id
               LEFT JOIN workspace_wiki ww ON ww.workspace_id = p.workspace_id WHERE p.id = %s""",
            (row["project_id"],),
        ).fetchone()
        recent = db.execute(
            """SELECT record_date, draft_revision, event_type, body FROM session_wiki_entries
               WHERE session_id = %s ORDER BY id DESC LIMIT 40""",
            (row["id"],),
        ).fetchall()
        # Whole ASCII terms and overlapping CJK pairs work without a tokenizer.
        terms = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
        terms.update(pair[1] for pair in re.finditer(r"(?=([\u3400-\u9fff]{2}))", text))
        lowered = [(item, item["body"].lower()) for item in recent]
        matched = [
            item for item, _ in sorted(
                lowered,
                key=lambda pair: sum(term in pair[1] for term in terms),
                reverse=True,
            )[:3]
        ]
        return {
            "session_history": [
                {"date": item["record_date"].isoformat(), "revision": item["draft_revision"],
                 "kind": item["event_type"], "excerpt": item["body"][:1800]}
                for item in matched
            ],
            "project_rules": (shared["project"] or "") if shared else "",
            "global_workspace_rules": (shared["workspace"] or "") if shared else "",
        }

    def session_action(self, db, row, user, action, data):
        session_id = row["id"]
        handoff = db.execute("SELECT * FROM handoffs WHERE session_id = %s", (session_id,)).fetchone()
        if action in ("wiki_view", "wiki_download", "wiki_save"):
            if (user == row["rd_id"] and not handoff) or action == "wiki_save":
                return 403, {"error": "這份 Session Wiki 尚不可讀取或編輯。"}, {}
            state = load_session(db, row)
            snapshot = state.snapshot
            if user == row["rd_id"]:
                submitted = self.materialize_handoff(handoff)
                snapshot = type(snapshot)(items=submitted.items, revision=submitted.revision)
            body, concepts = session_wiki(snapshot, handoff)
            if user == row["rd_id"]:
                concepts["discovery.md"] = ("Discovery Draft", "送審需求與證據", submitted.draft)
            entries = self.wiki_entries(
                db, session_id, handoff["submitted_at"] if user == row["rd_id"] else None,
            )
            days = daily_wiki(entries)
            if action == "wiki_download":
                return self.download_wiki(row["title"], {**concepts, **days})
            return 200, {"body": body, "revision": snapshot.revision, "can_edit": False,
                         "days": [{"date": day, "body": content} for _, day, content in days.values()]}, {}
        if user == row["rd_id"]:
            if not handoff or action not in ("rd_view", "rd_submit", "rd_rewrite"):
                return 403, {"error": "只有已送審的草稿可由指定 RD 處理。"}, {}
            review = self.materialize_handoff(handoff)
            if action == "rd_rewrite":
                if review.reply is not None:
                    raise UserInputError("這份草稿已有 RD 回覆。")
                try:
                    with turn_deadline():
                        result = self.server.rd_graph.invoke({
                            "draft": review.draft, "notes": review_text(data.get("notes")),
                        })
                except (ValueError, OSError, TypeError, KeyError):
                    raise UserInputError("目前無法整理回覆，可以手動編輯後送出。") from None
                return 200, {"draft_reply": result["reply"]}, {}
            if action == "rd_submit":
                review.submit(data.get("notes"), data.get("reply"))
                db.execute("UPDATE handoffs SET notes = %s, reply = %s WHERE session_id = %s",
                           (review.notes, review.reply, session_id))
                self.record_wiki(db, session_id, review.revision, "rd_reply", review.reply)
            return 200, review.view(), {}
        if action not in ("view", "explore", "handoff"):
            return 403, {"error": "需求方只能操作探索與交接。"}, {}
        strategy = row["strategy"] or self.server.strategy
        graph = self.server.graph_for(strategy)
        key = str(session_id)
        lock = self.server.lock_for_session(key)
        lock.acquire()
        try:
            pilot = PilotSession(graph, io.StringIO(), strategy=strategy)
            pilot.id = key
            restored = load_session(db, row)
            if action == "explore" and self.server.checkpointer is not None:
                discard_stale_thread(
                    self.server.checkpointer,
                    key,
                    restored.snapshot.revision,
                )
            graph.restore_session(pilot.id, restored)
            pilot.lookup_offer = (
                derived_lookup_offer(graph, pilot.id) if strategy == "br" else None
            )
            if handoff:
                pilot.handoff = self.materialize_handoff(handoff)
            if action == "handoff" and not handoff:
                snapshot = graph.export_snapshot(pilot.id)
                if not snapshot.items or data.get("revision") != snapshot.revision:
                    raise UserInputError("請先查看目前的草稿版本。")
                pilot.handoff = Handoff.create(snapshot.revision, render_draft(snapshot), snapshot.items)
                db.execute(
                    "INSERT INTO handoffs (session_id, submitted_revision, draft, items) VALUES (%s, %s, %s, %s)",
                    (session_id, snapshot.revision, pilot.handoff.draft,
                     Jsonb([item.model_dump(mode="json") for item in snapshot.items])),
                )
            if action == "explore":
                command = data.get("command")
                if not isinstance(command, dict):
                    raise UserInputError("請提供探索操作。")
                before = graph.export_snapshot(pilot.id)
                pilot.apply(command, retrieve=lambda text: self.retrieve_knowledge(db, row, text))
                after = graph.export_snapshot(pilot.id)
                if after.revision != before.revision:
                    changed = tuple(item for item in after.items if item not in before.items)
                    self.record_wiki(db, session_id, after.revision, "draft",
                                     render_draft(replace(after, items=changed)))
                before_messages = before.messages
                before_events = before.question_events
                after_session = graph.export_session(pilot.id)
                after_messages = after_session.snapshot.messages
                after_events = after_session.snapshot.question_events
                expected = row["state_version"]
                updated = db.execute(
                    """UPDATE discovery_sessions
                       SET state = %s, state_version = %s, state_schema_version = %s, updated_at = now()
                       WHERE id = %s AND state_version = %s""",
                    (
                        Jsonb(session_state_for_persist(after_session)),
                        expected + 1,
                        STATE_SCHEMA_VERSION,
                        session_id,
                        expected,
                    ),
                )
                if getattr(updated, "rowcount", None) == 0:
                    db.rollback()
                    return 409, {"error": "場次正在處理另一個操作，請稍後再試。"}, {}
                insert_messages(db, session_id, new_messages(before_messages, after_messages))
                insert_question_events(
                    db,
                    session_id,
                    new_question_events(before_events, after_events),
                    start_sequence=len(before_events),
                )
                sync_items(db, session_id, after.items)
                if command.get("action") == "review_decision":
                    db.execute("UPDATE handoffs SET decision = %s WHERE session_id = %s",
                               (pilot.handoff.decision, session_id))
                    label = "已採納 RD 回覆" if pilot.handoff.decision == "accepted" else "已退回 RD 回覆"
                    self.record_wiki(db, session_id, pilot.handoff.revision, "disposition", label)
            view = pilot.view()
            if view["handoff"]:
                view["handoff"]["invite"] = f"/rd?session={session_id}"
            return 200, view, {}
        finally:
            try:
                graph._sessions.pop(key, None)
            finally:
                lock.release()

    @staticmethod
    def materialize_handoff(row):
        from .domain import RequirementItem

        return Handoff(
            row["submitted_revision"], row["draft"], "",
            tuple(RequirementItem.model_validate(item) for item in row["items"]),
            row["reply"], row["notes"], row["decision"],
        )


def _store_encrypted_model_settings(plain):
    with connect() as db:
        db.execute(
            "UPDATE platform_model_settings SET settings = %s",
            (Jsonb(encrypt_model_settings(plain)),),
        )


def migrate_plaintext_model_settings():
    if not os.environ.get("PLATFORM_SETTINGS_KEY"):
        return
    try:
        with connect() as db:
            record = db.execute("SELECT settings FROM platform_model_settings").fetchone()
        if record is None:
            return
        stored = record["settings"]
        if "api_key" not in stored or not stored.get("api_key"):
            return
        plain = decrypt_model_settings(stored)
        if plain.get("api_key"):
            _store_encrypted_model_settings(plain)
    except (psycopg.Error, PoolTimeout):
        logging.error("Could not migrate plaintext platform model settings")
        raise RuntimeError("Could not migrate plaintext platform model settings") from None
    except UserInputError as error:
        logging.error("Could not migrate plaintext platform model settings: %s", error)
        raise RuntimeError("Could not migrate plaintext platform model settings") from None


def load_stored_model():
    with connect() as db:
        record = db.execute("SELECT settings FROM platform_model_settings").fetchone()
    if record is None:
        return None, False
    try:
        plain = decrypt_model_settings(record["settings"])
        model = make_model(plain)
        if "api_key" in record["settings"] and plain.get("api_key"):
            _store_encrypted_model_settings(plain)
        return model, False
    except (UserInputError, psycopg.Error, PoolTimeout) as error:
        if isinstance(error, (psycopg.Error, PoolTimeout)):
            logging.error("Stored model settings need repair: plaintext migration failed")
        else:
            logging.error("Stored model settings need repair: %s", error)
        print(
            "Stored model settings need repair. Check PLATFORM_SETTINGS_KEY or reset the model configuration.",
            flush=True,
        )
        return None, True


def platform_serve_kwargs():
    origin = os.environ.get("PLATFORM_ORIGIN", "http://127.0.0.1:8766")
    strategy = os.getenv("DISCOVERY_WEB_STRATEGY", "b")
    lookup = startup_lookup(os.environ, "br")
    trusted_proxy = os.getenv("PLATFORM_TRUSTED_PROXY")
    if origin.startswith("https://") and not trusted_proxy:
        logging.warning(
            "HTTPS platform has no PLATFORM_TRUSTED_PROXY. Configure the proxy peer IP "
            "to use forwarded client addresses for login rate limits."
        )
    model = environment_model()
    repair = False
    if model is None:
        model, repair = load_stored_model()
    else:
        migrate_plaintext_model_settings()
    setup_token = secrets.token_urlsafe(24) if model is None and not repair else None
    return {
        "origin": origin,
        "model": model,
        "lookup": lookup,
        "strategy": strategy,
        "trusted_proxy": trusted_proxy,
        "setup_token": setup_token,
    }


def announce_platform(origin, setup_token):
    print(f"Platform available at {origin}", flush=True)
    if setup_token:
        print(f"One-time browser model setup code: {setup_token}", flush=True)


def main():
    import uvicorn

    from .platform_asgi import create_platform_app

    kwargs = platform_serve_kwargs()
    host = os.getenv("PLATFORM_BIND", "127.0.0.1")
    port = int(os.getenv("PLATFORM_PORT", "8766"))
    with platform_checkpoint_saver() as checkpointer:
        app = create_platform_app(**kwargs, checkpointer=checkpointer)
        announce_platform(kwargs["origin"], kwargs["setup_token"])
        uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
