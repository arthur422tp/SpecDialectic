import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from discovery.asgi_security import SECURITY_HEADERS
from discovery.web_asgi import create_pilot_app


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


if __name__ == "__main__":
    unittest.main()
