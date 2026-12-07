"""Login rehash, disabled accounts, change_password, and logout_all without Postgres."""

import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import call, patch
from uuid import uuid4

from discovery.platform_db import password_hash, password_needs_rehash, verify_password
from discovery.platform_web import DUMMY_PASSWORD_HASH, PlatformHandler


BAD_LOGIN = "帳號或密碼不正確。"
PASSWORD = "test-only-password"
REPLACEMENT = "replacement-password"


def legacy_hash(password=PASSWORD):
    salt = bytes(range(16))
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


class _Db:
    def __init__(self, rows, rowcount=1):
        self.rows = list(rows)
        self.calls = []
        self.rowcount = rowcount

    def execute(self, query, params=None):
        self.calls.append((" ".join(str(query).split()), params))
        return self

    def fetchone(self):
        if not self.rows:
            return None
        return self.rows.pop(0)


class _Perform:
    def __init__(self):
        self.server = SimpleNamespace(origin="http://127.0.0.1:8766")
        self.headers = {"Cookie": "platform_login=" + "a" * 32}
        self.client_address = ("127.0.0.1", 9)

    def login_token(self):
        return PlatformHandler.login_token(self)

    def client_ip(self):
        return "127.0.0.1"

    def perform(self, db, action, data):
        return PlatformHandler.perform(self, db, action, data)


def _queries(db, fragment):
    return [params for query, params in db.calls if fragment in query]


def _has_query(db, sql):
    return any(query == " ".join(sql.split()) for query, _params in db.calls)


CAS_UPDATE = "UPDATE accounts SET password_hash = %s WHERE id = %s AND password_hash = %s"
LOGIN_CAS_UPDATE = (
    "UPDATE accounts SET password_hash = %s "
    "WHERE id = %s AND password_hash = %s AND disabled_at IS NULL"
)


class PlatformLoginLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.handler = _Perform()
        self.user = uuid4()

    def _login(self, db, password=PASSWORD, **fields):
        data = {"email": "owner@test.invalid", "password": password}
        data.update(fields)
        with patch("discovery.platform_web.reserve_login_attempt", return_value=True):
            return self.handler.perform(db, "login", data)

    def test_disabled_login_uses_same_message_as_bad_password(self):
        disabled = _Db([{
            "id": self.user,
            "email": "owner@test.invalid",
            "password_hash": password_hash(PASSWORD),
            "disabled_at": "2026-01-01T00:00:00Z",
        }])
        status, payload, headers = self._login(disabled)
        self.assertEqual(status, 401)
        self.assertEqual(payload, {"error": BAD_LOGIN})
        self.assertEqual(headers, {})
        self.assertEqual(_queries(disabled, "INSERT INTO login_sessions"), [])
        self.assertEqual(_queries(disabled, "UPDATE accounts SET password_hash"), [])

        legacy_disabled = _Db([{
            "id": self.user,
            "email": "owner@test.invalid",
            "password_hash": legacy_hash(),
            "disabled_at": "2026-01-01T00:00:00Z",
        }])
        status, payload, headers = self._login(legacy_disabled)
        self.assertEqual((status, payload, headers), (401, {"error": BAD_LOGIN}, {}))
        self.assertEqual(_queries(legacy_disabled, "UPDATE accounts SET password_hash"), [])
        self.assertEqual(_queries(legacy_disabled, "INSERT INTO login_sessions"), [])

        unknown = _Db([None])
        status, payload, _headers = self._login(unknown, password="wrong-password")
        self.assertEqual((status, payload), (401, {"error": BAD_LOGIN}))

    def test_legacy_login_always_pads_with_current_dummy_hash(self):
        stored = legacy_hash()
        cases = (
            ("wrong password", False, None, 401),
            ("disabled account", True, "2026-01-01T00:00:00Z", 401),
            ("successful login", True, None, 200),
        )
        for label, valid, disabled_at, expected_status in cases:
            with self.subTest(label):
                db = _Db([{
                    "id": self.user,
                    "email": "owner@test.invalid",
                    "password_hash": stored,
                    "disabled_at": disabled_at,
                }])
                with patch(
                    "discovery.platform_web.verify_password",
                    side_effect=(valid, False),
                ) as verified, patch(
                    "discovery.platform_web.password_hash",
                    return_value="$scrypt$ln=17,r=8,p=1$c2FsdA$ZGlnZXN0",
                ):
                    status, payload, _headers = self._login(db)
                self.assertEqual(status, expected_status)
                if expected_status == 401:
                    self.assertEqual(payload, {"error": BAD_LOGIN})
                self.assertEqual(
                    verified.call_args_list,
                    [call(PASSWORD, stored), call(PASSWORD, DUMMY_PASSWORD_HASH)],
                )

    def test_login_rehashes_legacy_hash_and_skips_current_hash(self):
        stored = legacy_hash()
        legacy = _Db([{
            "id": self.user,
            "email": "owner@test.invalid",
            "password_hash": stored,
            "disabled_at": None,
        }])
        status, payload, headers = self._login(legacy)
        self.assertEqual((status, payload), (200, {"ok": True}))
        self.assertIn("platform_login=", headers["Set_Cookie"])
        self.assertTrue(_has_query(legacy, LOGIN_CAS_UPDATE))
        updates = _queries(legacy, "UPDATE accounts SET password_hash")
        self.assertEqual(len(updates), 1)
        new_hash, account_id, previous = updates[0]
        self.assertEqual(account_id, self.user)
        self.assertEqual(previous, stored)
        self.assertTrue(new_hash.startswith("$scrypt$ln=17,"))
        self.assertTrue(verify_password(PASSWORD, new_hash))
        self.assertFalse(password_needs_rehash(new_hash))
        self.assertTrue(any("password_hash" in query and "disabled_at" in query for query, _params in legacy.calls))

        current_hash = password_hash(PASSWORD)
        current = _Db([{
            "id": self.user,
            "email": "owner@test.invalid",
            "password_hash": current_hash,
            "disabled_at": None,
        }])
        status, _payload, _headers = self._login(current)
        self.assertEqual(status, 200)
        self.assertEqual(_queries(current, "UPDATE accounts SET password_hash"), [])

    def test_session_lookup_rejects_disabled_accounts(self):
        db = _Db([None])
        status, payload, headers = self.handler.perform(db, "home", {})
        self.assertEqual((status, payload, headers), (401, {"error": "請先登入。"}, {}))
        query = db.calls[0][0]
        self.assertIn("disabled_at IS NULL", query)

    def test_logout_all_clears_every_session(self):
        db = _Db([{"id": self.user, "email": "owner@test.invalid"}])
        status, payload, headers = self.handler.perform(db, "logout_all", {})
        self.assertEqual((status, payload), (200, {"ok": True}))
        self.assertTrue(headers["Set_Cookie"].startswith("platform_login=; Max-Age=0"))
        self.assertIn("HttpOnly", headers["Set_Cookie"])
        self.assertEqual(_queries(db, "DELETE FROM login_sessions WHERE account_id"), [(self.user,)])

        anonymous = _Perform()
        anonymous.headers = {}
        missing = _Db([None])
        status, payload, _headers = anonymous.perform(missing, "logout_all", {})
        self.assertEqual((status, payload), (401, {"error": "請先登入。"}))
        self.assertEqual(_queries(missing, "DELETE FROM login_sessions"), [])

    def test_change_password_replaces_hash_and_drops_sessions(self):
        stored = password_hash(PASSWORD)
        db = _Db([
            {"id": self.user, "email": "owner@test.invalid"},
            {"password_hash": stored},
        ])
        status, payload, headers = self.handler.perform(db, "change_password", {
            "current_password": PASSWORD,
            "new_password": REPLACEMENT,
        })
        self.assertEqual((status, payload), (200, {"ok": True}))
        self.assertTrue(headers["Set_Cookie"].startswith("platform_login=; Max-Age=0"))
        self.assertTrue(_has_query(db, CAS_UPDATE))
        updates = _queries(db, "UPDATE accounts SET password_hash")
        self.assertEqual(len(updates), 1)
        new_hash, account_id, previous = updates[0]
        self.assertEqual(account_id, self.user)
        self.assertEqual(previous, stored)
        self.assertTrue(verify_password(REPLACEMENT, new_hash))
        self.assertFalse(verify_password(PASSWORD, new_hash))
        self.assertEqual(_queries(db, "DELETE FROM login_sessions WHERE account_id"), [(self.user,)])

    def test_change_password_rejects_wrong_current_short_new_and_bad_types(self):
        stored = password_hash(PASSWORD)
        wrong = _Db([
            {"id": self.user, "email": "owner@test.invalid"},
            {"password_hash": stored},
        ])
        status, payload, headers = self.handler.perform(wrong, "change_password", {
            "current_password": "not-the-password",
            "new_password": REPLACEMENT,
        })
        self.assertEqual((status, payload, headers), (401, {"error": BAD_LOGIN}, {}))
        self.assertEqual(_queries(wrong, "UPDATE accounts SET password_hash"), [])

        short = _Db([
            {"id": self.user, "email": "owner@test.invalid"},
            {"password_hash": stored},
        ])
        status, payload, _headers = self.handler.perform(short, "change_password", {
            "current_password": PASSWORD,
            "new_password": "too-short",
        })
        self.assertEqual((status, payload), (400, {"error": "密碼須為 12–256 字元。"}))
        self.assertEqual(_queries(short, "UPDATE accounts SET password_hash"), [])

        malformed = _Db([{"id": self.user, "email": "owner@test.invalid"}])
        status, payload, _headers = self.handler.perform(malformed, "change_password", {
            "current_password": 12,
            "new_password": REPLACEMENT,
        })
        self.assertEqual((status, payload), (400, {"error": "資料格式有誤。"}))
        self.assertEqual(_queries(malformed, "SELECT password_hash"), [])

    def test_login_rehash_aborts_when_compare_and_swap_misses(self):
        stored = legacy_hash()
        db = _Db([{
            "id": self.user,
            "email": "owner@test.invalid",
            "password_hash": stored,
            "disabled_at": None,
        }], rowcount=0)
        status, payload, headers = self._login(db)
        self.assertEqual((status, payload, headers), (401, {"error": BAD_LOGIN}, {}))
        self.assertTrue(_has_query(db, LOGIN_CAS_UPDATE))
        updates = _queries(db, "UPDATE accounts SET password_hash")
        self.assertEqual(len(updates), 1)
        _new_hash, account_id, previous = updates[0]
        self.assertEqual((account_id, previous), (self.user, stored))
        self.assertTrue(verify_password(PASSWORD, _new_hash))
        self.assertEqual(_queries(db, "INSERT INTO login_sessions"), [])
        self.assertEqual(_queries(db, "DELETE FROM login_sessions"), [])

    def test_change_password_aborts_when_compare_and_swap_misses(self):
        stored = password_hash(PASSWORD)
        db = _Db([
            {"id": self.user, "email": "owner@test.invalid"},
            {"password_hash": stored},
        ], rowcount=0)
        status, payload, headers = self.handler.perform(db, "change_password", {
            "current_password": PASSWORD,
            "new_password": REPLACEMENT,
        })
        self.assertEqual((status, payload, headers), (401, {"error": BAD_LOGIN}, {}))
        self.assertTrue(_has_query(db, CAS_UPDATE))
        updates = _queries(db, "UPDATE accounts SET password_hash")
        self.assertEqual(len(updates), 1)
        _new_hash, account_id, previous = updates[0]
        self.assertEqual((account_id, previous), (self.user, stored))
        self.assertTrue(verify_password(REPLACEMENT, _new_hash))
        self.assertEqual(_queries(db, "DELETE FROM login_sessions"), [])

    def test_change_password_missing_account_row_returns_401(self):
        db = _Db([
            {"id": self.user, "email": "owner@test.invalid"},
            None,
        ])
        status, payload, headers = self.handler.perform(db, "change_password", {
            "current_password": PASSWORD,
            "new_password": REPLACEMENT,
        })
        self.assertEqual((status, payload, headers), (401, {"error": BAD_LOGIN}, {}))
        self.assertEqual(_queries(db, "UPDATE accounts SET password_hash"), [])
        self.assertEqual(_queries(db, "DELETE FROM login_sessions"), [])
