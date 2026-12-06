import io
import unittest
from unittest.mock import Mock

from discovery.domain import RequirementItem
from discovery.runner import ARM_BUILDERS
from discovery.state import Snapshot
from discovery.web import PilotSession


class PilotSessionTests(unittest.TestCase):
    def test_transient_model_failure_keeps_exploration_open(self):
        def timeout(*_):
            raise TimeoutError()

        for strategy in ("b", "br"):
            with self.subTest(strategy=strategy):
                session = PilotSession(ARM_BUILDERS[strategy](timeout), io.StringIO())
                view = session.apply({"action": "message", "text": "Show daily counts."})
                self.assertEqual(view["status"], "exploring")
                self.assertEqual(view["messages"][0]["text"], "Show daily counts.")

    def test_inflight_upstream_request_observes_web_turn_deadline(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Event, Thread
        from time import monotonic
        from unittest.mock import patch

        from discovery.llm import ChatCompletionsModel

        release = Event()

        class StalledModel(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(200)
                self.send_header("Content-Length", "1")
                self.end_headers()
                release.wait(3)

        with ThreadingHTTPServer(("127.0.0.1", 0), StalledModel) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                client = ChatCompletionsModel(
                    f"http://127.0.0.1:{server.server_port}", "test", timeout=3,
                )
                session = PilotSession(ARM_BUILDERS["b"](client.complete), io.StringIO())
                started = monotonic()
                with patch.dict("os.environ", DISCOVERY_TURN_TIMEOUT_SECONDS="0.25"):
                    view = session.apply({"action": "message", "text": "Show daily counts."})
                self.assertLess(monotonic() - started, 2)
                self.assertEqual(view["status"], "exploring")
                self.assertEqual(session.graph.export_session(session.id).latest_outcome.error,
                                 "propose: TimeoutError")
            finally:
                release.set()
                server.shutdown()
                worker.join()

    def test_draft_preview_contains_only_committed_items(self):
        graph = Mock()
        graph.export_snapshot.return_value = Snapshot()
        session = PilotSession(graph, io.StringIO())
        self.assertEqual(session.view()["draft_items"], [])
        graph.export_snapshot.return_value = Snapshot(
            revision=1,
            items=(RequirementItem(
                id="item-1", category="open_question", content="Can RD access the order data?",
                source="human", evidence_ids=("message-1",),
                verification="unverified", verification_owner="rd",
            ),),
        )
        draft = session.view()
        self.assertEqual([item["category"] for item in draft["draft_items"]], ["open_question"])
        self.assertEqual(draft["draft_items"][0]["verification_owner"], "rd")
        self.assertIn("## Open questions", draft["draft"])

    def test_confirm_must_match_recommendation_shown_to_browser(self):
        graph = ARM_BUILDERS["br"](lambda *_: self.fail("control called model"))
        session = PilotSession(graph, io.StringIO())
        with self.assertRaises(ValueError):
            session.apply({"action": "confirm", "recommendation": None})

    def test_pause_resume_and_export_are_available_without_model(self):
        graph = ARM_BUILDERS["br"](lambda *_: self.fail("control called model"))
        trace = io.StringIO()
        session = PilotSession(graph, trace)
        self.assertEqual(session.apply({"action": "pause"})["status"], "paused")
        self.assertTrue(session.view()["draft"])
        self.assertEqual(session.apply({"action": "resume"})["status"], "exploring")
        self.assertIn('"event": "pause"', trace.getvalue())


class PilotHTTPTests(unittest.TestCase):
    def test_local_pilot_accepts_model_settings_from_start_form(self):
        import json
        from http.client import HTTPConnection
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Thread

        from discovery.web import PilotServer

        origin = "http://127.0.0.1:8765"
        with TemporaryDirectory() as directory, PilotServer(
            ("127.0.0.1", 0), model=None, trace_dir=Path(directory), origin=origin, access_code=None,
        ) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                connection.request("GET", "/api/session")
                response = connection.getresponse()
                self.assertTrue(json.loads(response.read())["needs_model"])
                settings = {"endpoint": "https://model.example.invalid/v1/chat/completions",
                            "model": "test-model", "api_key": "test-key"}
                connection.request("POST", "/api/session", json.dumps({
                    "mode": "quick", "model_settings": settings,
                }), {"Origin": origin, "Content-Type": "application/json"})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertNotIn(b"test-key", response.read())
                self.assertEqual(next(iter(server.sessions.values())).strategy, "b")
            finally:
                connection.close()
                server.shutdown()
                worker.join()

    def test_separate_browsers_and_confirmation_over_http(self):
        import json
        from http.client import HTTPConnection
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Thread

        from discovery.web import PilotServer

        class Model:
            def complete(self, prompt, raw):
                if "Rewrite the RD notes" in prompt:
                    return '{"reply":"我們還要確認行情更新頻率。"}'
                if "Independently evaluate" in prompt:
                    return '{"verdict":"converged","rationale":"Goal settled.","findings":[]}'
                if "Follow the review" in prompt:
                    return '{"mode":"summarize","reply":"Daily counts."}'
                evidence = json.loads(raw)["current_message"]["id"]
                return json.dumps({"operations": [{
                    "op": "add_item", "op_id": "goal",
                    "item": {"category": "objective", "content": "Show daily counts.",
                             "source": "human", "evidence_ids": [evidence]},
                }]})

        with TemporaryDirectory() as directory:
            origin = "https://pilot.example.test"
            server = PilotServer(("127.0.0.1", 0), model=Model(),
                                 trace_dir=Path(directory), origin=origin, access_code="code")
            worker = Thread(target=server.serve_forever)
            worker.start()
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)

            def request(method, path, data=None, cookie=None):
                headers = {"Origin": origin, "Content-Type": "application/json"}
                if cookie:
                    headers["Cookie"] = cookie
                connection.request(method, path, json.dumps(data) if data is not None else None, headers)
                response = connection.getresponse()
                return response.status, response.getheader("Set-Cookie"), response.read()

            try:
                self.assertEqual(request("GET", "/")[0], 200)
                self.assertEqual(request("POST", "/api/session", {"code": "wrong"})[0], 403)
                status, cookie, _ = request("POST", "/api/session", {"code": "code", "mode": "review"})
                self.assertEqual(status, 200)
                self.assertIn("HttpOnly; SameSite=Strict; Secure", cookie)
                cookie = cookie.split(";", 1)[0]
                self.assertEqual(request("GET", "/api/session")[0], 401)
                status, _, raw = request("POST", "/api/action",
                                         {"action": "message", "text": "Daily counts."}, cookie)
                self.assertEqual(status, 200)
                snapshot = json.loads(raw)
                recommendation = snapshot["recommendation"]
                self.assertEqual(snapshot["status"], "awaiting_confirmation")
                self.assertEqual(request("POST", "/api/action", {
                    "action": "confirm", "recommendation": {"turn_id": "stale", "revision": 0},
                }, cookie)[0], 400)
                status, _, raw = request("POST", "/api/action", {
                    "action": "confirm", "recommendation": recommendation,
                }, cookie)
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(raw)["status"], "completed")
                status, _, raw = request("POST", "/api/action", {
                    "action": "handoff", "revision": snapshot["revision"],
                }, cookie)
                self.assertEqual(status, 200)
                handoff = json.loads(raw)["handoff"]
                token = handoff["invite"].split("#")[1]
                self.assertEqual(request("GET", "/rd")[0], 200)
                self.assertEqual(request("POST", "/api/rd", {"action": "view", "token": "fake"})[0], 404)
                status, _, raw = request("POST", "/api/rd", {"action": "view", "token": token})
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(raw)["items"][0]["content"], "Show daily counts.")
                self.assertEqual(request("POST", "/api/action", {
                    "action": "review_decision", "decision": "accepted", "token": token,
                })[0], 401)
                status, _, raw = request("POST", "/api/rd", {
                    "action": "rewrite", "token": token, "notes": "Need source check.",
                })
                self.assertEqual(status, 200)
                self.assertIn("確認行情", json.loads(raw)["draft_reply"])
                _, _, raw = request("GET", "/api/session", cookie=cookie)
                self.assertIsNone(json.loads(raw)["handoff"]["reply"])
                write = {"action": "submit", "token": token,
                         "notes": "Need source check.", "reply": "RD edited this reply."}
                self.assertEqual(request("POST", "/api/rd", write)[0], 200)
                self.assertEqual(request("POST", "/api/rd", write)[0], 400)
                status, _, raw = request("POST", "/api/action", {
                    "action": "review_decision", "decision": "accepted",
                }, cookie)
                self.assertEqual(status, 200)
                result = json.loads(raw)
                self.assertEqual(result["handoff"]["decision"], "accepted")
                self.assertEqual(result["handoff"]["reply"], "RD edited this reply.")
                self.assertEqual(result["draft"], snapshot["draft"].replace(
                    "Awaiting requester confirmation", "Confirmed by requester",
                ))
            finally:
                connection.close()
                server.shutdown()
                worker.join()
                server.server_close()
