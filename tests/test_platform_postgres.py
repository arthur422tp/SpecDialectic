"""Opt-in integration test. Run against the disposable Compose PostgreSQL server."""

import io
import json
import os
import unittest
from contextlib import ExitStack
from http.client import HTTPConnection
from socket import create_connection
from threading import Thread
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from discovery.checkpointing import (
    close_postgres_saver,
    make_postgres_saver,
    postgres_dsn,
)
from discovery.platform_db import (
    close_pool,
    connect,
    create_workspace,
    migrate,
    provision_account,
    reserve_login_attempt,
    set_workspace_admin,
)
from discovery.platform_web import PlatformServer, platform_health_server


@unittest.skipUnless(os.getenv("TEST_PLATFORM_POSTGRES"), "requires Compose PostgreSQL")
class PlatformPostgresTests(unittest.TestCase):
    def test_role_isolation_and_state_after_server_restart(self):
        database = f"specdialectic_test_{uuid4().hex}"
        with psycopg.connect(autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            try:
                with patch.dict(os.environ, PGDATABASE=database):
                    self.exercise_platform()
            finally:
                close_pool()
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))

    def assert_messages_table_ready(self):
        with connect() as db:
            cols = {
                row["column_name"]
                for row in db.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_name = 'discovery_sessions'"""
                )
            }
            self.assertIn("state_schema_version", cols)
            default_row = db.execute(
                """SELECT column_default FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'discovery_sessions'
                     AND column_name = 'state_schema_version'"""
            ).fetchone()
            self.assertIsNotNone(default_row)
            self.assertRegex(default_row["column_default"] or "", r"\b4\b")
            exists = db.execute(
                """SELECT 1 FROM information_schema.tables
                   WHERE table_name = 'discovery_messages'"""
            ).fetchone()
            self.assertIsNotNone(exists)
            events_table = db.execute(
                """SELECT 1 FROM information_schema.tables
                   WHERE table_name = 'discovery_question_events'"""
            ).fetchone()
            self.assertIsNotNone(events_table)
            items_table = db.execute(
                """SELECT 1 FROM information_schema.tables
                   WHERE table_name = 'discovery_items'"""
            ).fetchone()
            self.assertIsNotNone(items_table)

    def exercise_platform(self):
        migrate()
        self.assert_messages_table_ready()
        migrate()
        password = "test-only-password"
        create_workspace("Workspace")
        create_workspace("Second")
        with self.assertRaises(ValueError):
            provision_account("owner@test.invalid", password, "Typo")
        provision_account("owner@test.invalid", password, "Workspace")
        provision_account("rd@test.invalid", password, "Workspace")
        provision_account("other@test.invalid", password, "Workspace")

        provision_account("rd@test.invalid", None, "Second")
        set_workspace_admin("rd@test.invalid", "Second")

        class Model:
            def complete(self, prompt, raw):
                context = json.loads(raw)
                current = context.get("current_message") or {}
                if current.get("text") == "Recall daily counts":
                    knowledge = context["scoped_knowledge"]
                    if not (
                        knowledge["session_history"]
                        and "Daily counts" in knowledge["session_history"][0]["excerpt"]
                        and knowledge["project_rules"] == "Project convention"
                        and knowledge["global_workspace_rules"] == "Release rules"
                    ):
                        raise AssertionError("Scoped knowledge was not retrieved")
                if "Rewrite the RD notes" in prompt:
                    return '{"reply":"RD 確認已收到。"}'
                if "Use a target only when grounded" in prompt:
                    return '{"patch":{"operations":[]},"action":{"mode":"defer","reply":"已記錄。"}}'
                if "Independently evaluate" in prompt:
                    return '{"verdict":"converged","rationale":"Ready.","findings":[]}'
                if "Follow the review" in prompt:
                    return '{"mode":"summarize","reply":"已記錄。"}'
                return json.dumps({"operations": [{
                    "op": "add_item", "op_id": "goal",
                    "item": {"category": "objective", "content": "Daily counts", "source": "human",
                             "evidence_ids": [context["current_message"]["id"]]},
                }]})

        origin = "http://127.0.0.1:8766"

        def start(**options):
            saver = make_postgres_saver(postgres_dsn())
            server = PlatformServer(
                ("127.0.0.1", 0),
                origin=origin,
                model=options.pop("model", Model()),
                checkpointer=saver,
                **options,
            )
            worker = Thread(target=server.serve_forever)
            worker.start()
            return server, worker

        def stop(server, worker):
            server.shutdown()
            worker.join()
            server.server_close()
            close_postgres_saver(server.checkpointer)

        def request(action, cookie=None, *, path="/api/platform", **fields):
            with_connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                headers = {"Origin": origin, "Content-Type": "application/json"}
                if cookie:
                    headers["Cookie"] = cookie
                with_connection.request("POST", path,
                                        json.dumps({"action": action, **fields}), headers)
                response = with_connection.getresponse()
                body = response.read()
                if response.getheader("Content-Type") == "application/zip":
                    return response.status, body, None
                return response.status, json.loads(body), response.getheader("Set-Cookie")
            finally:
                with_connection.close()

        def login(email):
            status, payload, cookie = request("login", email=email, password=password)
            self.assertEqual(status, 200, payload)
            return cookie.split(";")[0]

        server, thread = start(strategy="br")
        try:
            owner, rd, other = (login(f"{name}@test.invalid") for name in ("owner", "rd", "other"))
            self.assertEqual(request("view", owner, id="invalid")[:2],
                             (400, {"error": "資料格式有誤。"}))
            for _ in range(5):
                self.assertEqual(request("login", email="unknown@test.invalid", password="wrong")[0], 401)
            self.assertEqual(request("login", email=" Unknown@test.invalid ", password="wrong")[0], 429)
            # Other accounts behind the same NAT retain their own login budget.
            for index in range(30):
                self.assertEqual(request("login", email=f"unknown-{index}@test.invalid", password="wrong")[0], 401)
            login("owner@test.invalid")

            # Rotate the source address while targeting one account.
            with connect() as db:
                for index in range(20):
                    self.assertTrue(reserve_login_attempt(db, f"192.0.2.{index + 1}", "target@test.invalid"))
                self.assertFalse(reserve_login_attempt(db, "192.0.2.21", "target@test.invalid"))
                self.assertTrue(reserve_login_attempt(db, "192.0.2.21", "another@test.invalid"))

            with platform_health_server(0) as health, ExitStack() as sockets:
                for _ in range(16):
                    sockets.enter_context(create_connection(("127.0.0.1", server.server_port), timeout=2))
                excess = sockets.enter_context(create_connection(("127.0.0.1", server.server_port), timeout=2))
                probe = HTTPConnection("127.0.0.1", health.server_port, timeout=2)
                try:
                    with excess.makefile("rb") as response:
                        self.assertEqual(response.readline(), b"HTTP/1.0 503 Service Unavailable\r\n")
                    probe.request("GET", "/healthz")
                    self.assertEqual(probe.getresponse().status, 200)
                finally:
                    probe.close()

            workspace = request("home", owner)[1]["workspaces"][0]["id"]
            status, dashboard, _ = request("create_project", owner, workspace_id=workspace,
                                           name="First Project", rd_email="rd@test.invalid")
            self.assertEqual(status, 200, dashboard)
            project = dashboard["projects"][0]["id"]
            request("create_project", owner, workspace_id=workspace,
                    name="Second Project", rd_email="other@test.invalid")
            self.assertEqual([p["name"] for p in request("home", rd)[1]["projects"]], ["First Project"])
            self.assertEqual(request("wiki_save", rd, scope="workspace", id=workspace, revision=0, body="Forbidden")[0], 403)
            self.assertEqual(request("wiki_save", owner, scope="workspace", id=workspace, revision=0, body="Release rules")[0], 200)
            self.assertEqual(request("wiki_view", rd, scope="workspace", id=workspace)[1]["body"], "Release rules")
            self.assertEqual(request("wiki_view", other, scope="project", id=project)[0], 404)
            self.assertEqual(request("wiki_save", owner, scope="project", id=project, revision=0, body="Project convention")[0], 200)
            status, created, _ = request("create_session", owner, project_id=project, rd_email="rd@test.invalid", title="Orders", mode="review")
            self.assertEqual(status, 200, created)
            session = created["id"]
            self.assertEqual(request("view", other, id=session)[0], 404)
            self.assertEqual(request("rd_view", rd, id=session)[0], 403)
            self.assertEqual(request("wiki_view", rd, id=session, scope="session")[0], 403)
            status, draft, _ = request("explore", owner, id=session, command={"action": "message", "text": "Daily counts"})
            self.assertEqual(status, 200, draft)
            # Place the first day in the previous Taipei calendar day.
            with connect() as db:
                db.execute("UPDATE session_wiki_entries SET recorded_at = recorded_at - interval '1 day' WHERE session_id = %s",
                           (session,))
            status, recalled, _ = request("explore", owner, id=session, command={
                "action": "message", "text": "Recall daily counts",
            })
            self.assertEqual(status, 200, recalled)
            self.assertEqual(request("handoff", owner, id=session, revision=draft["revision"])[0], 200)
            self.assertEqual(request("rd_rewrite", rd, id=session, notes="Report available")[0], 200)
            self.assertIsNone(request("rd_view", rd, id=session)[1]["reply"])
            self.assertEqual(request("rd_submit", rd, id=session, notes="Report available", reply="每日可更新")[0], 200)

            # Account lifecycle after the main flow, then a fresh owner login for the restarted server.
            status, payload, _cleared = request("logout_all", owner)
            self.assertEqual(status, 200, payload)
            self.assertEqual(request("home", owner)[0], 401)
            owner = login("owner@test.invalid")

            status, payload, _cleared = request(
                "change_password", owner,
                current_password=password, new_password="replacement-password",
            )
            self.assertEqual(status, 200, payload)
            self.assertEqual(request("home", owner)[0], 401)
            self.assertEqual(request("login", email="owner@test.invalid", password=password)[0], 401)
            password = "replacement-password"
            owner = login("owner@test.invalid")

            from discovery.platform_db import disable_account
            disable_account("other@test.invalid")
            self.assertEqual(
                request("login", email="other@test.invalid", password="test-only-password")[0], 401,
            )
        finally:
            stop(server, thread)
        server, thread = start()
        try:
            draft = request("view", owner, id=session)[1]
            self.assertEqual(draft["messages"][0]["text"], "Daily counts")
            self.assertEqual(draft["handoff"]["reply"], "每日可更新")
            self.assertEqual(request("rd_view", rd, id=session)[1]["reply"], "每日可更新")
            self.assertEqual(request("explore", owner, id=session, command={
                "action": "review_decision", "decision": "accepted",
            })[1]["handoff"]["decision"], "accepted")
            self.assertEqual(draft["status"], "awaiting_confirmation")
            status, quick, _ = request(
                "create_session", owner, project_id=project, rd_email="rd@test.invalid",
                title="Follow-up", mode="quick",
            )
            self.assertEqual(status, 200, quick)
            status, view, _ = request("explore", owner, id=quick["id"], command={
                "action": "message", "text": "One more detail",
            })
            self.assertEqual(status, 200, view)
            self.assertEqual(view["status"], "exploring")
            with connect() as db:
                stored = db.execute(
                    "SELECT state FROM discovery_sessions WHERE id = %s",
                    (quick["id"],),
                ).fetchone()["state"]
                stale_revision = stored["snapshot"]["revision"] + 1
                stored["snapshot"]["revision"] = stale_revision
                db.execute(
                    "UPDATE discovery_sessions SET state = %s WHERE id = %s",
                    (Jsonb(stored), quick["id"]),
                )
            status, rebuilt, _ = request("explore", owner, id=quick["id"], command={
                "action": "message", "text": "Rebuild from the database snapshot",
            })
            self.assertEqual(status, 200, rebuilt)
            checkpoint = server.checkpointer.get_tuple({
                "configurable": {"thread_id": quick["id"]},
            })
            self.assertGreaterEqual(
                checkpoint.checkpoint["channel_values"]["committed_revision"],
                stale_revision,
            )
            days = request("wiki_view", rd, scope="session", id=session)[1]["days"]
            self.assertEqual(len(days), 2)
            self.assertIn("每日可更新", days[0]["body"])
            self.assertIn("已採納 RD 回覆", days[0]["body"])
            self.assertIn("Daily counts", days[1]["body"])
            status, bundle, _ = request("wiki_download", rd, scope="session", id=session)
            self.assertEqual(status, 200)
            with ZipFile(io.BytesIO(bundle)) as archive:
                self.assertIn('okf_version: "0.3"', archive.read("index.md").decode())
                self.assertIn("Daily counts", archive.read("discovery.md").decode())
                self.assertIn("記錄時間", archive.read(days[1]["date"] + ".md").decode())
        finally:
            stop(server, thread)


        from cryptography.fernet import Fernet

        key = Fernet.generate_key().decode()
        server, thread = start(model=None, setup_token="setup-only")
        try:
            fields = {"endpoint": "https://model.example.invalid/v1/chat/completions",
                      "model": "test-model", "api_key": "test-key"}
            self.assertEqual(request(None, path="/api/setup", setup_token="wrong", **fields)[0], 403)
            with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": ""}):
                status, payload, _ = request(None, path="/api/setup", setup_token="setup-only", **fields)
            self.assertEqual(status, 400, payload)
            self.assertIn("PLATFORM_SETTINGS_KEY", payload["error"])
            with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": key}):
                self.assertEqual(request(None, path="/api/setup", setup_token="setup-only", **fields)[:2],
                                 (200, {"ok": True}))
            self.assertEqual(request(None, path="/api/setup", setup_token="setup-only", **fields)[0], 403)
            with connect() as db:
                saved = db.execute("SELECT settings FROM platform_model_settings").fetchone()
                self.assertNotIn("api_key", saved["settings"])
                self.assertIn("api_key_enc", saved["settings"])
                self.assertEqual(saved["settings"]["model"], "test-model")
                self.assertEqual(saved["settings"]["endpoint"], fields["endpoint"])
        finally:
            stop(server, thread)


if __name__ == "__main__":
    unittest.main()
