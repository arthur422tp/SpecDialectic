"""Platform message load/commit wiring."""

import unittest
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from discovery.session_persistence import STATE_SCHEMA_VERSION
from discovery.state import Message, QuestionEvent

MIGRATION_008 = (
    Path(__file__).resolve().parents[1] / "migrations" / "008_messages_and_schema_version.sql"
)
MIGRATION_009 = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "009_question_events_and_schema_version.sql"
)
MIGRATION_010 = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "010_items_and_schema_version.sql"
)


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
        if "FROM discovery_question_events" in sql:
            return FakeResult(rows=[{
                "id": "qe1", "turn_id": "t", "message_id": "m1", "text": "why?",
                "target_item_id": None, "sequence": 0,
            }])
        if "FROM discovery_items" in sql:
            return FakeResult(rows=[{
                "id": "i1", "category": "requirement", "content": "counts",
                "source": "human", "stance": "proposed", "verification": "not_applicable",
                "revision": 1, "payload": {"evidence_ids": ["m1"]}, "sequence": 0,
            }])
        if sql.strip().startswith("UPDATE discovery_sessions"):
            return FakeResult(rowcount=self.rowcount_for_update)
        return FakeResult()

    def rollback(self):
        self.rolled_back = True


class Migration008InvariantTests(unittest.TestCase):
    def test_migration_sets_state_schema_default_to_current_version(self):
        sql = MIGRATION_008.read_text(encoding="utf-8")
        self.assertIn("ALTER COLUMN state_schema_version SET DEFAULT 2", sql)


class Migration009InvariantTests(unittest.TestCase):
    def test_migration_creates_question_events_table_and_schema_v3(self):
        sql = MIGRATION_009.read_text(encoding="utf-8")
        self.assertIn("discovery_question_events", sql)
        self.assertIn("state_schema_version = 3", sql)
        self.assertIn("ordinality - 1", sql)


class Migration010InvariantTests(unittest.TestCase):
    def test_migration_creates_items_table_and_schema_v4(self):
        sql = MIGRATION_010.read_text(encoding="utf-8")
        self.assertIn("discovery_items", sql)
        self.assertIn("state_schema_version = 4", sql)
        self.assertIn("jsonb_typeof(item.elem) = 'object'", sql)


class CreateSessionSchemaVersionTests(unittest.TestCase):
    def test_create_session_insert_includes_schema_version(self):
        from discovery.platform_web import PlatformHandler, PlatformServer

        class SessionInsertDb:
            def __init__(self):
                self.statements = []
                self.params = []

            def execute(self, sql, params=None):
                self.statements.append(sql)
                self.params.append(params)
                if "INSERT INTO discovery_sessions" in sql:
                    return FakeResult(rows=[{"id": uuid4()}])
                return FakeResult()

        user = uuid4()
        db = SessionInsertDb()
        handler = PlatformHandler.__new__(PlatformHandler)
        handler.server = PlatformServer(
            ("127.0.0.1", 0), origin="http://127.0.0.1:9", model=object(), strategy="b",
        )
        handler.create_session(
            db,
            user,
            {
                "project_id": str(uuid4()),
                "title": "Orders",
                "rd_email": "rd@test.invalid",
                "mode": "review",
            },
        )

        insert_sql = next(s for s in db.statements if "INSERT INTO discovery_sessions" in s)
        self.assertIn("state_schema_version", insert_sql)
        insert_params = next(
            p for s, p in zip(db.statements, db.params) if "INSERT INTO discovery_sessions" in s
        )
        self.assertIn(STATE_SCHEMA_VERSION, insert_params)


class LoadSessionTests(unittest.TestCase):
    def test_load_session_hydrates_messages(self):
        from discovery.platform_web import load_session
        db = FakeDb()
        row = {"id": "11111111-1111-1111-1111-111111111111",
               "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION, "state": None}
        session = load_session(db, row)
        self.assertEqual(session.snapshot.messages[0].id, "m1")
        self.assertTrue(any("discovery_messages" in s for s in db.statements))

    def test_load_session_hydrates_question_events(self):
        from discovery.platform_web import load_session

        db = FakeDb()
        row = {
            "id": "11111111-1111-1111-1111-111111111111",
            "state_version": 1,
            "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None,
        }
        session = load_session(db, row)
        self.assertEqual(session.snapshot.question_events[0].id, "qe1")
        self.assertTrue(any("discovery_question_events" in s for s in db.statements))

    def test_load_session_hydrates_items(self):
        from discovery.platform_web import load_session

        db = FakeDb()
        row = {
            "id": "11111111-1111-1111-1111-111111111111",
            "state_version": 1,
            "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None,
        }
        session = load_session(db, row)
        self.assertEqual(session.snapshot.items[0].id, "i1")
        self.assertTrue(any("discovery_items" in s for s in db.statements))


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
                self.params.append(params)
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
            "requester_id": user, "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION,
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
        update_params = next(
            p for s, p in zip(db.statements, db.params) if "UPDATE discovery_sessions" in s
        )
        self.assertEqual(update_params[2], STATE_SCHEMA_VERSION)
        persisted = update_params[0].obj
        self.assertEqual(persisted["snapshot"]["messages"], [])
        self.assertEqual(persisted["snapshot"]["question_events"], [])

    def test_explore_commit_inserts_question_events(self):
        from unittest.mock import patch

        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None, "title": "t",
        }
        db = self._explore_db(row)
        handler, server = self._handler()
        new_event = QuestionEvent(
            id="qe-new", turn_id="t", message_id="m1", text="?", target_item_id=None,
        )

        def add_question_event(pilot, _command, retrieve=None):
            current = pilot.graph.export_session(pilot.id)
            pilot.graph.restore_session(
                pilot.id,
                replace(
                    current,
                    snapshot=replace(
                        current.snapshot,
                        question_events=(*current.snapshot.question_events, new_event),
                    ),
                ),
            )

        with patch("discovery.platform_web.PilotSession.apply", add_question_event), server:
            status, _payload, _headers = handler.session_action(
                db, row, user, "explore", {"command": {"action": "pause"}},
            )
        self.assertEqual(status, 200)
        self.assertTrue(any("INSERT INTO discovery_question_events" in sql for sql in db.statements))
        insert_params = next(
            p for s, p in zip(db.statements, db.params)
            if s and "INSERT INTO discovery_question_events" in s
        )
        self.assertEqual(insert_params[1], "qe-new")
        self.assertEqual(insert_params[6], 0)

    def test_explore_commit_syncs_items(self):
        from unittest.mock import patch

        from discovery.domain import RequirementItem

        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None, "title": "t",
        }
        db = self._explore_db(row)
        handler, server = self._handler()
        item = RequirementItem(
            id="item-1",
            category="requirement",
            content="daily counts",
            source="human",
            evidence_ids=("m1",),
            stance="proposed",
        )

        def add_item(pilot, _command, retrieve=None):
            current = pilot.graph.export_session(pilot.id)
            pilot.graph.restore_session(
                pilot.id,
                replace(
                    current,
                    snapshot=replace(current.snapshot, items=(item, "note")),
                ),
            )

        with patch("discovery.platform_web.PilotSession.apply", add_item), server:
            status, _payload, _headers = handler.session_action(
                db, row, user, "explore", {"command": {"action": "pause"}},
            )
        self.assertEqual(status, 200)
        self.assertTrue(any("DELETE FROM discovery_items" in sql for sql in db.statements))
        self.assertTrue(any("INSERT INTO discovery_items" in sql for sql in db.statements))
        persisted = next(
            p[0].obj for s, p in zip(db.statements, db.params)
            if s and "UPDATE discovery_sessions" in s
        )
        self.assertEqual(persisted["snapshot"]["items"], ["note"])

    def test_cas_conflict_skips_message_insert(self):
        from unittest.mock import patch

        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION,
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
        self.assertFalse(any("INSERT INTO discovery_question_events" in sql for sql in db.statements))
        self.assertFalse(any("DELETE FROM discovery_items" in sql for sql in db.statements))
        self.assertFalse(any("INSERT INTO discovery_items" in sql for sql in db.statements))


class SchemaErrorMappingTests(unittest.TestCase):
    def test_unsupported_schema_uses_user_message(self):
        from discovery.platform_web import map_persistence_error
        from discovery.session_persistence import UnsupportedStateSchema

        status, body = map_persistence_error(
            UnsupportedStateSchema("too_new", "場次資料版本過新，請升級應用程式。")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "場次資料版本過新，請升級應用程式。")