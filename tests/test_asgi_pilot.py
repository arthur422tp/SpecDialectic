import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from discovery.asgi_security import SECURITY_HEADERS
from discovery.web_asgi import create_pilot_app


def _sse_events(body):
    events = []
    for block in body.split("\n\n"):
        event, data = "message", None
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = json.loads(line.split(":", 1)[1].strip())
        if data is not None:
            events.append((event, data))
    return events


class PilotAsgiTests(unittest.TestCase):
    def test_session_and_pause_still_json(self):
        class Model:
            def complete(self, prompt, raw):
                return '{"operations":[],"mode":"ask","reply":"Hi","question":"Q?","target":null}'

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="b",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started = client.post("/api/session", json={"mode": "quick"}, headers=headers)
                self.assertEqual(started.status_code, 200)
                self.assertIn("pilot_session=", started.headers["set-cookie"])
                self.assertIn("HttpOnly", started.headers["set-cookie"])
                self.assertEqual(
                    started.headers["content-security-policy"],
                    SECURITY_HEADERS["Content-Security-Policy"],
                )
                page = client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertIn("text/html", page.headers["content-type"])
                paused = client.post("/api/action", json={"action": "pause"}, headers=headers)
                self.assertEqual(paused.status_code, 200)
                self.assertEqual(paused.headers["content-type"].split(";")[0], "application/json")
                self.assertIn(
                    paused.json()["status"],
                    ("paused", "exploring", "completed", "awaiting_confirmation"),
                )
                restored = client.get("/api/session")
                self.assertEqual(restored.status_code, 200)
                self.assertEqual(restored.json()["status"], paused.json()["status"])
                missing = client.post("/api/rd", json={"action": "view", "token": "missing"}, headers=headers)
                self.assertEqual(missing.status_code, 404)
                denied = client.post(
                    "/api/action", json={"action": "pause"}, headers={"Origin": "https://evil.example"},
                )
                self.assertEqual(denied.status_code, 403)

    def test_message_returns_sse_done_view(self):
        class Model:
            def complete(self, prompt, raw):
                if "Independently evaluate" in prompt:
                    return '{"verdict":"continue","rationale":"Need more.","findings":[]}'
                if "Follow the review" in prompt:
                    return '{"mode":"ask","reply":"Hi","question":"Q?","target":null}'
                return '{"operations":[]}'

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="b",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started = client.post("/api/session", json={"mode": "quick"}, headers=headers)
                self.assertEqual(started.status_code, 200)
                with client.stream(
                    "POST", "/api/action", json={"action": "message", "text": "hello"}, headers=headers,
                ) as response:
                    self.assertIn("text/event-stream", response.headers["content-type"])
                    body = b"".join(response.iter_bytes()).decode()
        events = _sse_events(body)
        self.assertIn("event: done", body)
        self.assertTrue(any(kind == "progress" for kind, _ in events))
        self.assertEqual(events[-1][0], "done")
        self.assertIn(events[-1][1]["status"], ("exploring", "awaiting_confirmation", "paused", "completed"))
        self.assertIn("messages", events[-1][1])

    def test_lookup_interrupt_sse_done_includes_offer(self):
        class Model:
            def complete(self, prompt, raw):
                context = json.loads(raw)
                if "Independently evaluate" in prompt:
                    evidence = context["current_message"]["id"]
                    return json.dumps({
                        "verdict": "continue",
                        "rationale": "Need docs.",
                        "findings": [
                            {
                                "description": "The requester can name the audience.",
                                "owner": "pm",
                                "user_actionable": True,
                                "decision_impact": "Who the first release is for.",
                                "evidence_ids": [evidence],
                                "item_ids": [],
                                "suggested_mode": "clarify",
                                "public_lookup": False,
                            },
                            {
                                "description": "Public docs may change options.",
                                "owner": "rd",
                                "user_actionable": False,
                                "decision_impact": "Provider options.",
                                "evidence_ids": [evidence],
                                "item_ids": [],
                                "suggested_mode": None,
                                "public_lookup": True,
                            },
                        ],
                    })
                if "Follow the review" in prompt:
                    return '{"mode":"clarify","reply":"After lookup. Q?","question":"Q?","target":null}'
                return '{"operations":[]}'

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=lambda: (),
                strategy="br",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started = client.post("/api/session", json={"mode": "review"}, headers=headers)
                self.assertEqual(started.status_code, 200)
                with client.stream(
                    "POST", "/api/action",
                    json={"action": "message", "text": "Need public coverage?"},
                    headers=headers,
                ) as response:
                    self.assertIn("text/event-stream", response.headers["content-type"])
                    body = b"".join(response.iter_bytes()).decode()
        done = _sse_events(body)[-1]
        self.assertEqual(done[0], "done")
        self.assertIsNotNone(done[1]["lookup_offer"])

    def test_plan_reply_sse_includes_token_deltas(self):
        from discovery.nodes import emit_reply_delta

        class Model:
            def complete(self, prompt, raw, on_delta=None):
                context = json.loads(raw)
                if "Independently evaluate" in prompt:
                    emit_reply_delta('{"verdict"')
                    evidence = context["current_message"]["id"]
                    return json.dumps({
                        "verdict": "continue",
                        "rationale": "Need a name.",
                        "findings": [{
                            "description": "The requester can name the audience.",
                            "owner": "pm",
                            "user_actionable": True,
                            "decision_impact": "Who the first release is for.",
                            "evidence_ids": [evidence],
                            "item_ids": [],
                            "suggested_mode": "clarify",
                        }],
                    })
                if "Follow the review" in prompt:
                    if on_delta:
                        on_delta("Hel")
                        on_delta("lo")
                    return '{"mode":"answer","reply":"Hello","question":null,"target":null}'
                emit_reply_delta('{"operations"')
                return '{"operations":[]}'

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="br",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started = client.post("/api/session", json={"mode": "review"}, headers=headers)
                self.assertEqual(started.status_code, 200)
                with client.stream(
                    "POST", "/api/action", json={"action": "message", "text": "hello"}, headers=headers,
                ) as response:
                    self.assertIn("text/event-stream", response.headers["content-type"])
                    body = b"".join(response.iter_bytes()).decode()
        events = _sse_events(body)
        tokens = [payload["text"] for kind, payload in events if kind == "token"]
        self.assertEqual(tokens, ["Hel", "lo"])
        self.assertIn("event: token", body)
        self.assertEqual(events[-1][0], "done")
        self.assertIn("Hello", events[-1][1]["messages"][-1]["text"])

    def test_disconnect_cancels_inflight_turn(self):
        from threading import Event
        from unittest.mock import patch

        from discovery.transport import TurnCancelled, turn_cancel
        from discovery.web import PilotSession

        started = Event()
        seen = {}

        def slow(self, data, retrieve=None):
            cancel = turn_cancel.get()
            seen["cancel"] = cancel
            started.set()
            cancel.wait(3)
            raise TurnCancelled()

        with TemporaryDirectory() as directory:
            app = create_pilot_app(
                model=object(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="b",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started_session = client.post("/api/session", json={"mode": "quick"}, headers=headers)
                self.assertEqual(started_session.status_code, 200)
                with patch.object(PilotSession, "apply", slow), client.stream(
                    "POST", "/api/action", json={"action": "message", "text": "hello"}, headers=headers,
                ) as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(started.wait(2))
        self.assertEqual(seen["cancel"].reason, "disconnect")
        self.assertTrue(seen["cancel"].is_set())

    def test_turn_deadline_ends_stream_with_error(self):
        from unittest.mock import patch

        from discovery.transport import TURN_TIMEOUT_MESSAGE, TurnCancelled, turn_cancel

        class Model:
            def complete(self, prompt, raw, on_delta=None):
                cancel = turn_cancel.get()
                if cancel is None or not cancel.wait(2):
                    return '{"operations":[]}'
                raise TurnCancelled()

        with TemporaryDirectory() as directory, patch.dict("os.environ", {"DISCOVERY_TURN_TIMEOUT_SECONDS": "0.25"}):
            app = create_pilot_app(
                model=Model(),
                trace_dir=Path(directory),
                origin="http://testserver",
                access_code=None,
                lookup=None,
                strategy="b",
            )
            with TestClient(app) as client:
                headers = {"Origin": "http://testserver"}
                started = client.post("/api/session", json={"mode": "quick"}, headers=headers)
                self.assertEqual(started.status_code, 200)
                with client.stream(
                    "POST", "/api/action", json={"action": "message", "text": "hello"}, headers=headers,
                ) as response:
                    self.assertIn("text/event-stream", response.headers["content-type"])
                    body = b"".join(response.iter_bytes()).decode()
        events = _sse_events(body)
        self.assertEqual(events[-1][0], "error")
        self.assertEqual(events[-1][1]["error"], TURN_TIMEOUT_MESSAGE)
        self.assertNotIn("event: done", body)


if __name__ == "__main__":
    unittest.main()
