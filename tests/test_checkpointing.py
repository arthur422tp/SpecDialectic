import os
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from discovery.checkpointing import (
    CHECKPOINT_ALLOWLIST,
    discard_stale_thread,
    platform_checkpoint_saver,
)
from discovery.graph import build_a, build_b
from discovery.state import Action, ModelAttempt, Proposal, Session, Snapshot


def _saver():
    return InMemorySaver(
        serde=JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_ALLOWLIST),
    )


class CheckpointingTests(unittest.TestCase):
    def test_strict_msgpack_allowlist_round_trips_model_attempt(self):
        with patch.dict(os.environ, {"LANGGRAPH_STRICT_MSGPACK": "true"}):
            serde = JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_ALLOWLIST)
            attempt = ModelAttempt(id="attempt-1", stage="review", elapsed_seconds=0.25)

            kind, payload = serde.dumps_typed(attempt)

            self.assertEqual(serde.loads_typed((kind, payload)), attempt)

    def test_turn_ignores_configurable_thread_id_override(self):
        saver = _saver()
        graph = build_a(reply=lambda _state: Action("ok"), checkpointer=saver)
        seen = {}
        original = graph.graph.invoke

        def invoke(payload, config):
            seen["config"] = config
            return original(payload, config)

        graph.graph.invoke = invoke
        graph.turn(
            "session-1",
            "hello",
            configurable={"thread_id": "other-session", "retrieve": lambda _text: {}},
        )

        self.assertEqual(seen["config"]["configurable"]["thread_id"], "session-1")
        self.assertIsNotNone(
            saver.get_tuple({"configurable": {"thread_id": "session-1"}}),
        )
        self.assertIsNone(
            saver.get_tuple({"configurable": {"thread_id": "other-session"}}),
        )

    def test_retrieve_callable_is_not_stored_in_checkpoint_channels(self):
        saver = _saver()
        graph = build_b(
            propose=lambda _state: Proposal({"operations": []}, Action("ok")),
            configurable_retrieve=True,
            checkpointer=saver,
        )

        graph.turn(
            "session-1",
            "hello",
            configurable={"retrieve": lambda text: {"query": text}},
        )

        saved = saver.get_tuple({"configurable": {"thread_id": "session-1"}})
        self.assertFalse(
            any(callable(value) for value in saved.checkpoint["channel_values"].values()),
        )

    def test_discard_stale_thread_deletes_older_inmemory_checkpoint(self):
        saver = _saver()
        graph = build_a(reply=lambda _state: Action("ok"), checkpointer=saver)
        graph.turn("session-1", "hello")

        discarded = discard_stale_thread(saver, "session-1", db_revision=1)

        self.assertTrue(discarded)
        self.assertIsNone(
            saver.get_tuple({"configurable": {"thread_id": "session-1"}}),
        )

    def test_discard_stale_thread_keeps_current_inmemory_checkpoint(self):
        saver = _saver()
        graph = build_a(reply=lambda _state: Action("ok"), checkpointer=saver)
        graph.turn("session-1", "hello")

        discarded = discard_stale_thread(saver, "session-1", db_revision=0)

        self.assertFalse(discarded)
        self.assertIsNotNone(
            saver.get_tuple({"configurable": {"thread_id": "session-1"}}),
        )

    def test_discard_stale_thread_deletes_checkpoint_when_read_fails(self):
        class CorruptSaver:
            def __init__(self):
                self.deleted = []

            def get_tuple(self, _config):
                raise ValueError("corrupt checkpoint payload includes secret text")

            def delete_thread(self, thread_id):
                self.deleted.append(thread_id)

        saver = CorruptSaver()

        with self.assertLogs(level="WARNING") as logs:
            discarded = discard_stale_thread(saver, "session-1", db_revision=2)

        self.assertTrue(discarded)
        self.assertEqual(saver.deleted, ["session-1"])
        self.assertNotIn("secret text", " ".join(logs.output))

    def test_migrate_sets_up_checkpoint_tables_after_sql_migrations(self):
        import discovery.platform_db as platform_db

        events = []

        class DB:
            def execute(self, _sql, _params=None):
                return self

            def fetchone(self):
                return None

        @contextmanager
        def connection():
            events.append("sql")
            yield DB()
            events.append("sql-committed")

        with TemporaryDirectory() as directory, patch.object(
            platform_db, "MIGRATIONS", Path(directory),
        ), patch.object(
            platform_db, "connect", connection,
        ), patch.object(
            platform_db,
            "setup_checkpoint_tables",
            side_effect=lambda: events.append("checkpoint"),
        ):
            platform_db.migrate()

        self.assertEqual(events, ["sql", "sql-committed", "checkpoint"])

    def test_platform_compiles_graph_with_injected_checkpointer(self):
        from discovery.platform_web import PlatformServer

        saver = _saver()
        with patch("discovery.platform_web.build_web_graph") as build, PlatformServer(
            ("127.0.0.1", 0),
            origin="http://127.0.0.1:9",
            model=object(),
            checkpointer=saver,
        ) as server:
            server.graph_for("b")

        self.assertIs(build.call_args.kwargs["checkpointer"], saver)

    def test_platform_discards_stale_checkpoint_before_explore(self):
        from discovery.platform_web import PlatformHandler, PlatformServer
        from discovery.session_persistence import SESSION

        saver = _saver()
        user = uuid4()
        session_id = uuid4()
        row = {
            "id": session_id,
            "strategy": "b",
            "rd_id": uuid4(),
            "project_id": uuid4(),
            "state_version": 1,
            "state_schema_version": 4,
            "state": SESSION.dump_python(
                Session(snapshot=Snapshot(revision=3)),
                mode="json",
            ),
            "title": "t",
        }

        class DB:
            def execute(self, *_args, **_kwargs):
                return self

            def fetchone(self):
                return None

            def fetchall(self):
                return []

        with patch(
            "discovery.platform_web.PilotSession.apply",
            lambda *_args, **_kwargs: None,
        ), patch(
            "discovery.platform_web.discard_stale_thread",
        ) as discard, PlatformServer(
            ("127.0.0.1", 0),
            origin="http://127.0.0.1:9",
            model=object(),
            checkpointer=saver,
        ) as server:
            handler = PlatformHandler.__new__(PlatformHandler)
            handler.server = server
            handler.session_action(
                DB(),
                row,
                user,
                "explore",
                {"command": {"action": "pause"}},
            )

        discard.assert_called_once_with(saver, str(session_id), 3)

    def test_platform_checkpoint_saver_uses_pg_environment_when_available(self):
        saver = object()
        with patch(
            "discovery.checkpointing.postgres_dsn",
            return_value="dbname=checkpoint",
        ), patch(
            "discovery.checkpointing.make_postgres_saver",
            return_value=saver,
        ) as make, patch(
            "discovery.checkpointing.close_postgres_saver",
        ) as close:
            with platform_checkpoint_saver() as actual:
                self.assertIs(actual, saver)

        make.assert_called_once_with("dbname=checkpoint")
        close.assert_called_once_with(saver)


if __name__ == "__main__":
    unittest.main()
