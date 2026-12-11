"""Connection pool checkout and explore CAS without a long row lock."""

import threading
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

from discovery.errors import UserInputError
from discovery.platform_web import PlatformHandler, PlatformServer, restore_state
from discovery.session_persistence import STATE_SCHEMA_VERSION


def _handler(server):
    handler = PlatformHandler.__new__(PlatformHandler)
    handler.server = server
    handler.headers = {}
    return handler


class _Result:
    def __init__(self, sql, row, user, *, conflict=False, advisory_busy=False):
        self.sql = sql
        self.rowcount = 0 if conflict and "UPDATE discovery_sessions" in sql else 1
        self._row = row
        self._user = user
        self._advisory_busy = advisory_busy

    def fetchone(self):
        if "pg_try_advisory_xact_lock" in self.sql:
            return {"acquired": not self._advisory_busy}
        if "login_sessions" in self.sql:
            return {"id": self._user, "email": "owner@test.invalid"}
        if "discovery_sessions s" in self.sql:
            return self._row
        return None

    def fetchall(self):
        return []


class _DB:
    def __init__(self, row, user, *, conflict=False, advisory_busy=False):
        self.row = row
        self.user = user
        self.conflict = conflict
        self.advisory_busy = advisory_busy
        self.statements = []
        self.params = []
        self.rolled_back = False

    def execute(self, sql, params=None, **_kwargs):
        self.statements.append(sql)
        self.params.append(params)
        return _Result(
            sql,
            self.row,
            self.user,
            conflict=self.conflict,
            advisory_busy=self.advisory_busy,
        )

    def rollback(self):
        self.rolled_back = True


class ExploreCasTests(unittest.TestCase):
    def _run(self, action, data, *, conflict=False, advisory_busy=False, spy=None):
        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
            "requester_id": user, "state_version": 1, "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None, "title": "t",
        }
        db = _DB(row, user, conflict=conflict, advisory_busy=advisory_busy)
        origin = "http://127.0.0.1:9"
        patcher = patch("discovery.platform_web.PilotSession.apply", spy or (lambda *args, **kwargs: None))
        with patcher, PlatformServer(("127.0.0.1", 0), origin=origin, model=object(), strategy="b") as server:
            handler = _handler(server)
            during = {}

            def wrapped(pilot, command, retrieve=None):
                probe = server.lock_for_session(session_id)
                held = []

                def other_thread():
                    acquired = probe.acquire(blocking=False)
                    held.append(acquired)
                    if acquired:
                        probe.release()

                watcher = threading.Thread(target=other_thread)
                watcher.start()
                watcher.join(1)
                during["locked"] = held == [False]
                during["sql"] = list(db.statements)
                if spy:
                    return spy(pilot, command, retrieve)
                return None

            with patch("discovery.platform_web.PilotSession.apply", wrapped):
                try:
                    status, payload, _headers = handler.perform(db, action, data | {"id": str(session_id)})
                except UserInputError:
                    status, payload = None, None
            return db, status, payload, during

    def test_explore_cas_conflict_returns_409_without_row_lock_during_apply(self):
        db, status, payload, during = self._run(
            "explore", {"command": {"action": "pause"}}, conflict=True,
        )
        self.assertEqual(status, 409)
        self.assertEqual(payload["error"], "場次正在處理另一個操作，請稍後再試。")
        self.assertTrue(db.rolled_back)
        self.assertTrue(during["locked"])
        self.assertTrue(during["sql"])
        self.assertFalse(any("FOR UPDATE" in sql for sql in during["sql"]))
        update = next(sql for sql in db.statements if "UPDATE discovery_sessions" in sql)
        self.assertIn("WHERE id = %s AND state_version = %s", update)
        params = next(params for sql, params in zip(db.statements, db.params) if "UPDATE discovery_sessions" in sql)
        self.assertEqual(params[1], 2)
        self.assertEqual(params[2], STATE_SCHEMA_VERSION)
        self.assertEqual(params[4], 1)
        self.assertIn("state_schema_version", update)

    def test_explore_advisory_conflict_returns_409_before_model_call(self):
        called = []

        db, status, payload, _during = self._run(
            "explore",
            {"command": {"action": "pause"}},
            advisory_busy=True,
            spy=lambda *_args, **_kwargs: called.append(True),
        )

        self.assertEqual(status, 409)
        self.assertEqual(payload["error"], "場次正在處理另一個操作，請稍後再試。")
        self.assertEqual(called, [])
        self.assertTrue(any("pg_try_advisory_xact_lock" in sql for sql in db.statements))
        self.assertFalse(any("discovery_sessions s" in sql for sql in db.statements))

    def test_handoff_keeps_short_row_lock(self):
        db, _status, _payload, _during = self._run("handoff", {"revision": 0})
        locked = [sql for sql in db.statements if "FOR UPDATE" in sql]
        self.assertTrue(locked)
        self.assertIn("discovery_sessions", locked[0])

    def test_restore_state_requires_schema_version(self):
        from discovery.session_persistence import UnsupportedStateSchema
        with self.assertRaises(UnsupportedStateSchema):
            restore_state({"state_version": 2, "state": None})  # missing state_schema_version

    def test_incremented_state_version_still_restores(self):
        session = restore_state({
            "state_version": 2,
            "state_schema_version": STATE_SCHEMA_VERSION,
            "state": None,
        })
        self.assertEqual(session.snapshot.revision, 0)


class PoolConnectionTests(unittest.TestCase):
    def test_connect_checks_out_dict_row_pool_connection(self):
        import discovery.platform_db as dbmod

        dbmod.close_pool()
        sentinel = object()

        @contextmanager
        def checkout():
            yield sentinel

        with patch.object(dbmod, "ConnectionPool") as Pool:
            Pool.return_value.connection = checkout
            with dbmod.pool_connection() as conn:
                self.assertIs(conn, sentinel)
            with dbmod.connect() as conn:
                self.assertIs(conn, sentinel)
            kwargs = Pool.call_args.kwargs["kwargs"]
            self.assertEqual(kwargs["row_factory"].__name__, "dict_row")
            self.assertEqual(kwargs["connect_timeout"], 5)
        dbmod.close_pool()
        Pool.return_value.close.assert_called()
