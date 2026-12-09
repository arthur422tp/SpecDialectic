import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from discovery.asgi_security import SECURITY_HEADERS
from discovery.platform_asgi import create_platform_app
from discovery.platform_db import password_hash

PASSWORD = "test-only-password"
ORIGIN = "http://testserver"


class _Db:
    def __init__(self, ones=(), alls=()):
        self.ones = list(ones)
        self.alls = [list(batch) for batch in alls]
        self.rowcount = 1

    def execute(self, query, params=None):
        return self

    def fetchone(self):
        if not self.ones:
            return None
        return self.ones.pop(0)

    def fetchall(self):
        if not self.alls:
            return []
        return self.alls.pop(0)


def _scripted_connect(databases):
    pending = list(databases)

    @contextmanager
    def connect():
        yield pending.pop(0)

    return connect


class PlatformAsgiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_platform_app(origin=ORIGIN, model=object(), strategy="b")

    def test_healthz_checks_database_on_the_app(self):
        with patch("discovery.platform_web.connect", _scripted_connect([_Db()])), TestClient(self.app) as client:
            ready = client.get("/healthz")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json(), {"ok": True})
        self.assertEqual(ready.headers["content-type"].split(";")[0], "application/json")
        self.assertEqual(
            ready.headers["content-security-policy"],
            SECURITY_HEADERS["Content-Security-Policy"],
        )

        @contextmanager
        def broken():
            raise psycopg.OperationalError("down")
            yield None

        with patch("discovery.platform_web.connect", broken), TestClient(self.app) as client:
            down = client.get("/healthz")
        self.assertEqual(down.status_code, 503)
        self.assertEqual(down.json(), {"ok": False})

    def test_login_and_home_stay_json(self):
        user = uuid4()
        account = {
            "id": user,
            "email": "owner@test.invalid",
            "password_hash": password_hash(PASSWORD),
            "disabled_at": None,
        }
        home_account = {"id": user, "email": "owner@test.invalid"}
        workspaces = [{"id": str(uuid4()), "name": "Workspace"}]
        databases = [
            _Db(ones=[None]),
            _Db(ones=[account]),
            _Db(ones=[home_account], alls=[workspaces, [], [], []]),
        ]
        headers = {"Origin": ORIGIN}
        with patch("discovery.platform_web.connect", _scripted_connect(databases)), patch(
            "discovery.platform_web.reserve_login_attempt", return_value=True,
        ), TestClient(self.app) as client:
            denied = client.post(
                "/api/platform",
                json={"action": "login", "email": "owner@test.invalid", "password": PASSWORD},
                headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(denied.status_code, 403)
            anonymous = client.post(
                "/api/platform",
                json={"action": "explore", "id": str(uuid4()), "command": {"action": "pause"}},
                headers=headers,
            )
            self.assertEqual(anonymous.status_code, 401)
            self.assertEqual(anonymous.headers["content-type"].split(";")[0], "application/json")
            started = client.post(
                "/api/platform",
                json={"action": "login", "email": "owner@test.invalid", "password": PASSWORD},
                headers=headers,
            )
            self.assertEqual(started.status_code, 200)
            self.assertEqual(started.json(), {"ok": True})
            self.assertIn("platform_login=", started.headers["set-cookie"])
            self.assertIn("HttpOnly", started.headers["set-cookie"])
            home = client.get("/api/platform")
            self.assertEqual(home.status_code, 200)
            self.assertEqual(home.json()["email"], "owner@test.invalid")
            self.assertEqual(home.json()["workspaces"], workspaces)
            page = client.get("/")
            self.assertEqual(page.status_code, 200)
            self.assertIn("text/html", page.headers["content-type"])


if __name__ == "__main__":
    unittest.main()
