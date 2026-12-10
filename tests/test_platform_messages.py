"""Platform message load/commit wiring."""

import unittest
from uuid import uuid4

from discovery.session_persistence import STATE_SCHEMA_VERSION, new_messages, session_state_for_persist
from discovery.state import Message, Session, Snapshot


class FakeResult:
    def __init__(self, rowcount=1, rows=None):
        self.rowcount = rowcount
        self._rows = rows or []

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeDb:
    def __init__(self):
        self.statements = []
        self.params = []
        self.rowcount_for_update = 1

    def execute(self, sql, params=None):
        self.statements.append(sql)
        self.params.append(params)
        if "FROM discovery_messages" in sql:
            return FakeResult(rows=[{
                "id": "m1", "role": "user", "text": "hi", "turn_id": "t",
                "sequence": 1, "is_control": False, "public_sources": [],
            }])
        if sql.strip().startswith("UPDATE discovery_sessions"):
            return FakeResult(rowcount=self.rowcount_for_update)
        return FakeResult()

    def rollback(self):
        self.rolled_back = True


class LoadSessionTests(unittest.TestCase):
    def test_load_session_hydrates_messages(self):
        from discovery.platform_web import load_session
        db = FakeDb()
        row = {"id": "11111111-1111-1111-1111-111111111111",
               "state_version": 1, "state_schema_version": 2, "state": None}
        session = load_session(db, row)
        self.assertEqual(session.snapshot.messages[0].id, "m1")
        self.assertTrue(any("discovery_messages" in s for s in db.statements))


class CommitMessagesTests(unittest.TestCase):
    def test_insert_messages_sql(self):
        from discovery.session_persistence import insert_messages
        db = FakeDb()
        insert_messages(db, "11111111-1111-1111-1111-111111111111", (
            Message("a", "user", "x", turn_id="t", sequence=1),
        ))
        self.assertTrue(any("INSERT INTO discovery_messages" in s for s in db.statements))


class CasSchemaVersionTests(unittest.TestCase):
    def _explore_db(self, row, *, conflict=False):
        class Result:
            def __init__(self, sql):
                self.sql = sql
                self.rowcount = 0 if conflict and "UPDATE discovery_sessions" in sql else 1

            def fetchone(self):
                return None

            def fetchall(self):
                return []

        class Db:
            def __init__(self):
                self.statements = []
                self.params = []
                self.rolled_back = False

            def execute(self, sql, params=None, **_kwargs):
                self.statements.append(sql)
                if "UPDATE discovery_sessions" in sql:
                    self.params = params
                return Result(sql)

            def rollback(self):
                self.rolled_back = True

        return Db()

    def _handler(self):
        from discovery.platform_web import PlatformHandler, PlatformServer

        handler = PlatformHandler.__new__(PlatformHandler)
        server = PlatformServer(("127.0.0.1", 0), origin="http://127.0.0.1:9", model=object(), strategy="b")
        handler.server = server
        return handler, server

    def test_cas_update_sets_schema_version(self):
        from unittest.mock import patch

        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": 2,
            "state": None, "title": "t",
        }
        db = self._explore_db(row)
        handler, server = self._handler()
        with patch("discovery.platform_web.PilotSession.apply"), server:
            status, _payload, _headers = handler.session_action(
                db, row, user, "explore", {"command": {"action": "pause"}},
            )
        self.assertEqual(status, 200)
        update = next(sql for sql in db.statements if "UPDATE discovery_sessions" in sql)
        self.assertIn("state_schema_version", update)
        self.assertEqual(db.params[2], STATE_SCHEMA_VERSION)
        persisted = db.params[0].obj
        self.assertEqual(persisted["snapshot"]["messages"], [])

    def test_cas_conflict_skips_message_insert(self):
        from unittest.mock import patch

        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": 2,
            "state": None, "title": "t",
        }
        db = self._explore_db(row, conflict=True)
        handler, server = self._handler()
        with patch("discovery.platform_web.PilotSession.apply"), server:
            status, payload, _headers = handler.session_action(
                db, row, user, "explore", {"command": {"action": "pause"}},
            )
        self.assertEqual(status, 409)
        self.assertTrue(db.rolled_back)
        self.assertFalse(any("INSERT INTO discovery_messages" in sql for sql in db.statements))


class SchemaErrorMappingTests(unittest.TestCase):
    def test_unsupported_schema_uses_user_message(self):
        from discovery.session_persistence import UnsupportedStateSchema
        from discovery.platform_web import map_persistence_error

        status, body = map_persistence_error(
            UnsupportedStateSchema("too_new", "場次資料版本過新，請升級應用程式。")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "場次資料版本過新，請升級應用程式。")