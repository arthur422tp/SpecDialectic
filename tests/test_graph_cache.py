"""Compile each strategy graph once and inject retrieve per turn."""

import json
import threading
import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from discovery.graph import build_br
from discovery.llm import build_web_graph, get_or_build_graph
from discovery.state import Action, Review


class GraphCacheTests(unittest.TestCase):
    def test_get_or_build_graph_caches_by_strategy(self):
        builds = []

        def factory(strategy):
            builds.append(strategy)
            return object()

        cache = {}
        first = get_or_build_graph(cache, "b", factory)
        second = get_or_build_graph(cache, "b", factory)
        other = get_or_build_graph(cache, "br", factory)
        self.assertIs(first, second)
        self.assertIsNot(first, other)
        self.assertEqual(builds, ["b", "br"])

    def test_constructor_retrieve_used_without_config(self):
        seen = {}

        def extract(state):
            seen["knowledge"] = state.get("scoped_knowledge")
            return {"operations": []}

        graph = build_br(
            extract=extract,
            review=lambda _state: Review("continue", "ok"),
            plan=lambda _state: Action("noted"),
            retrieve=lambda text: {"via": "ctor", "q": text},
        )
        graph.turn("s", "hello")
        self.assertEqual(seen["knowledge"], {"via": "ctor", "q": "hello"})

    def test_config_retrieve_preferred_over_constructor(self):
        seen = {}

        def extract(state):
            seen["knowledge"] = state.get("scoped_knowledge")
            return {"operations": []}

        graph = build_br(
            extract=extract,
            review=lambda _state: Review("continue", "ok"),
            plan=lambda _state: Action("noted"),
            retrieve=lambda _text: {"via": "ctor"},
        )
        graph.turn(
            "s", "hello",
            configurable={"retrieve": lambda text: {"via": "config", "q": text}},
        )
        self.assertEqual(seen["knowledge"], {"via": "config", "q": "hello"})

    def test_web_graph_reads_retrieve_from_turn_config(self):
        seen = {}

        def model(instruction, context):
            if "scoped_knowledge" not in seen:
                seen["scoped_knowledge"] = json.loads(context).get("scoped_knowledge")
            if "Independently evaluate" in instruction:
                return '{"verdict":"converged","rationale":"Ready.","findings":[]}'
            if "Follow the review" in instruction:
                return '{"mode":"summarize","reply":"已記錄。"}'
            return '{"operations":[]}'

        graph = build_web_graph("br", model, configurable_retrieve=True)
        graph.turn("s", "Recall", configurable={"retrieve": lambda text: {"hit": text}})
        self.assertEqual(seen["scoped_knowledge"], {"hit": "Recall"})

    def test_web_b_graph_reads_retrieve_from_turn_config(self):
        seen = {}

        def model(_instruction, context):
            seen["scoped_knowledge"] = json.loads(context).get("scoped_knowledge")
            return json.dumps({
                "patch": {"operations": []},
                "action": {"mode": "defer", "reply": "已記錄。"},
            })

        graph = build_web_graph("b", model, configurable_retrieve=True)
        graph.turn("s", "Recall", configurable={"retrieve": lambda text: {"hit": text}})
        self.assertEqual(seen["scoped_knowledge"], {"hit": "Recall"})


class ServerGraphCacheTests(unittest.TestCase):
    def test_platform_session_actions_compile_each_strategy_once(self):
        from discovery.platform_web import PlatformHandler, PlatformServer

        calls = []
        real = build_web_graph

        def counting(strategy, model, **kwargs):
            calls.append(strategy)
            return real(strategy, model, **kwargs)

        origin = "http://127.0.0.1:8766"
        with patch("discovery.platform_web.build_web_graph", counting), PlatformServer(
            ("127.0.0.1", 0), origin=origin, model=object(), strategy="b",
        ) as server:
            handler = PlatformHandler.__new__(PlatformHandler)
            handler.server = server
            user = uuid4()
            row = {
                "id": uuid4(), "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
                "state_version": 1, "state_schema_version": 4, "state": None, "title": "t",
            }

            class DB:
                def execute(self, *_args, **_kwargs):
                    return self

                def fetchone(self):
                    return None

                def fetchall(self):
                    return []

            db = DB()
            handler.session_action(db, row, user, "view", {})
            handler.session_action(db, row, user, "view", {})
            self.assertEqual(calls, ["b"])

    def test_platform_explore_passes_retrieve_callable(self):
        from discovery.platform_web import PlatformHandler, PlatformServer

        passed = []

        def spy(self, data, retrieve=None):
            passed.append(retrieve)
            return None

        origin = "http://127.0.0.1:8766"
        with patch("discovery.platform_web.PilotSession.apply", spy), PlatformServer(
            ("127.0.0.1", 0), origin=origin, model=object(), strategy="b",
        ) as server:
            handler = PlatformHandler.__new__(PlatformHandler)
            handler.server = server
            user = uuid4()
            row = {
                "id": uuid4(), "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
                "state_version": 1, "state_schema_version": 4, "state": None, "title": "t",
            }

            class DB:
                def execute(self, *_args, **_kwargs):
                    return self

                def fetchone(self):
                    return None

                def fetchall(self):
                    return []

            handler.session_action(DB(), row, user, "explore", {"command": {"action": "pause"}})
            self.assertEqual(len(passed), 1)
            self.assertTrue(callable(passed[0]))
            self.assertIsInstance(passed[0]("term"), dict)

    def test_overlapping_view_does_not_clobber_explore_writeback(self):
        from discovery.platform_web import PlatformHandler, PlatformServer

        session_id = uuid4()
        written = {}
        ready = threading.Event()
        gate = threading.Barrier(2)
        errors = []
        threads = {}

        class DB:
            def execute(self, sql, params=None, **_kwargs):
                if isinstance(sql, str) and "UPDATE discovery_sessions" in sql and "SET state" in sql:
                    payload = params[0]
                    written["state"] = getattr(payload, "obj", payload)
                return self

            def fetchone(self):
                return None

            def fetchall(self):
                return []

        def spy(pilot, _data, retrieve=None):
            current = pilot.graph.export_session(pilot.id)
            pilot.graph.restore_session(
                pilot.id, replace(current, snapshot=replace(current.snapshot, revision=7)),
            )
            ready.set()
            try:
                gate.wait(timeout=1)
            except threading.BrokenBarrierError:
                pass
            return None

        origin = "http://127.0.0.1:8766"
        with patch("discovery.platform_web.PilotSession.apply", spy), PlatformServer(
            ("127.0.0.1", 0), origin=origin, model=object(), strategy="b",
        ) as server:
            handler = PlatformHandler.__new__(PlatformHandler)
            handler.server = server
            user = uuid4()
            row = {
                "id": session_id, "strategy": "b", "rd_id": uuid4(), "project_id": uuid4(),
                "state_version": 1, "state_schema_version": 4, "state": None, "title": "t",
            }
            graph = server.graph_for("b")
            original_restore = graph.restore_session

            def restore(key, session):
                original_restore(key, session)
                if threading.current_thread() is threads.get("view"):
                    try:
                        gate.wait(timeout=1)
                    except threading.BrokenBarrierError:
                        pass

            graph.restore_session = restore

            def run(action, data):
                try:
                    handler.session_action(DB(), row, user, action, data)
                except Exception as exc:
                    errors.append(exc)

            explore = threading.Thread(
                target=run, args=("explore", {"command": {"action": "pause"}}),
            )
            view = threading.Thread(target=run, args=("view", {}))
            threads["view"] = view
            explore.start()
            self.assertTrue(ready.wait(2), "explore did not reach apply")
            view.start()
            explore.join(3)
            view.join(3)
            self.assertFalse(explore.is_alive())
            self.assertFalse(view.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(written["state"]["snapshot"]["revision"], 7)
            self.assertNotIn(str(session_id), graph._sessions)

    def test_pilot_compiles_each_strategy_once(self):
        from pathlib import Path

        from discovery.web import PilotRuntime

        calls = []

        def counting(strategy, model, **_kwargs):
            calls.append(strategy)
            return object()

        with TemporaryDirectory() as directory, patch(
            "discovery.web.build_web_graph", counting,
        ):
            runtime = PilotRuntime(
                model=object(), trace_dir=Path(directory),
                origin="http://127.0.0.1:8765", access_code=None, strategy="b",
            )
            runtime.start_session({})
            runtime.start_session({})
            self.assertEqual(calls, ["b"])
            self.assertEqual(
                {session.strategy for session in runtime.sessions.values()}, {"b"},
            )
            runtime.close_traces()


if __name__ == "__main__":
    unittest.main()
