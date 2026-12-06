import io
import unittest
from unittest.mock import Mock

from discovery.domain import RequirementItem
from discovery.state import Snapshot
from discovery.runner import ARM_BUILDERS
from discovery.web import PilotSession


class PilotSessionTests(unittest.TestCase):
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
    def test_separate_browsers_and_confirmation_over_http(self):
        import json
        from http.client import HTTPConnection
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Thread

        from discovery.web import PilotServer

        class Model:
            def complete(self, prompt, _):
                if "Independently evaluate" in prompt:
                    return '{"verdict":"converged","rationale":"Goal settled.","findings":[]}'
                if "Follow the review" in prompt:
                    return '{"mode":"summarize","reply":"Daily counts."}'
                return '{"operations":[]}'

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
                status, cookie, _ = request("POST", "/api/session", {"code": "code"})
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
            finally:
                connection.close()
                server.shutdown()
                worker.join()
                server.server_close()
