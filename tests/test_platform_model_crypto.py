"""Platform setup and startup keep API keys encrypted at rest."""

import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import psycopg
from cryptography.fernet import Fernet

from discovery.platform_web import (
    PlatformHandler,
    load_stored_model,
    main,
    migrate_plaintext_model_settings,
)
from discovery.settings_crypto import encrypt_model_settings


ENDPOINT = "https://model.example.invalid/v1/chat/completions"
MODEL = "test-model"
API_KEY = "secret-key"


def _fields(**overrides):
    data = {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY, "setup_token": "setup-only"}
    data.update(overrides)
    return data


class _Handler:
    def __init__(self):
        self.server = SimpleNamespace(setup_token="setup-only", model=None)
        self.sent = None

    def send_json(self, status, payload, **headers):
        self.sent = (status, payload)

    def setup_model(self, data):
        PlatformHandler.setup_model(self, data)


class _Db:
    def __init__(self, row):
        self.row = row
        self.calls = []

    def execute(self, query, params=None):
        self.calls.append((str(query), params))
        return self

    def fetchone(self):
        return self.row

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FailingUpdateDb(_Db):
    def execute(self, query, params=None):
        if "UPDATE platform_model_settings" in str(query):
            raise psycopg.OperationalError(f"write failed for {API_KEY}")
        return super().execute(query, params)


def _without_master_key():
    return patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": ""})


class PlatformModelCryptoTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode()

    def test_setup_rejects_api_key_without_master_key(self):
        handler = _Handler()
        db = _Db({"singleton": True})
        with _without_master_key(), patch("discovery.platform_web.connect", return_value=db):
            handler.setup_model(_fields())
        self.assertEqual(handler.sent[0], 400)
        self.assertIn("PLATFORM_SETTINGS_KEY", handler.sent[1]["error"])
        self.assertEqual(db.calls, [])
        self.assertIsNone(handler.server.model)

    def test_setup_stores_ciphertext_not_api_key(self):
        handler = _Handler()
        db = _Db({"singleton": True})
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.connect", return_value=db
        ):
            handler.setup_model(_fields())
        self.assertEqual(handler.sent, (200, {"ok": True}))
        self.assertIsNone(handler.server.setup_token)
        stored = db.calls[0][1][0].obj
        self.assertNotIn("api_key", stored)
        self.assertIn("api_key_enc", stored)
        self.assertEqual(stored["model"], MODEL)
        self.assertEqual(handler.server.model._api_key, API_KEY)

    def test_load_decrypts_ciphertext_for_make_model(self):
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}):
            stored = encrypt_model_settings(_fields())
        db = _Db({"settings": stored})
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.connect", return_value=db
        ):
            model, repair = load_stored_model()
        self.assertFalse(repair)
        self.assertEqual(model._api_key, API_KEY)
        self.assertTrue(all("UPDATE" not in query for query, _params in db.calls))

    def test_load_migrates_plaintext_when_master_key_present(self):
        db = _Db({"settings": {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY}})
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.connect", return_value=db
        ):
            model, repair = load_stored_model()
        self.assertFalse(repair)
        self.assertEqual(model._api_key, API_KEY)
        updates = [params for query, params in db.calls if "UPDATE" in query]
        self.assertEqual(len(updates), 1)
        stored = updates[0][0].obj
        self.assertNotIn("api_key", stored)
        self.assertIn("api_key_enc", stored)

    def test_load_fails_closed_when_plaintext_migration_fails(self):
        db = _FailingUpdateDb({
            "settings": {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY},
        })
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.connect", return_value=db
        ), patch("builtins.print"):
            with self.assertLogs(level="ERROR") as logs:
                model, repair = load_stored_model()
        self.assertIsNone(model)
        self.assertTrue(repair)
        self.assertNotIn(API_KEY, "\n".join(logs.output))

    def test_environment_migration_failure_aborts_startup(self):
        db = _FailingUpdateDb({
            "settings": {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY},
        })
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.connect", return_value=db
        ):
            with self.assertLogs(level="ERROR") as logs:
                with self.assertRaises(RuntimeError):
                    migrate_plaintext_model_settings()
        self.assertNotIn(API_KEY, "\n".join(logs.output))

    def test_load_refuses_plaintext_api_key_without_master_key(self):
        db = _Db({"settings": {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY}})
        with _without_master_key(), patch("discovery.platform_web.connect", return_value=db):
            with self.assertLogs(level="ERROR") as logs:
                model, repair = load_stored_model()
        self.assertIsNone(model)
        self.assertTrue(repair)
        self.assertNotIn(API_KEY, "\n".join(logs.output))
        self.assertTrue(all("UPDATE" not in query for query, _params in db.calls))

    def test_load_reports_repair_when_ciphertext_cannot_be_read(self):
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}):
            stored = encrypt_model_settings(_fields())
        db = _Db({"settings": stored})
        other = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": other}), patch(
            "discovery.platform_web.connect", return_value=db
        ), patch("builtins.print") as printed:
            with self.assertLogs(level="ERROR") as logs:
                model, repair = load_stored_model()
        self.assertIsNone(model)
        self.assertTrue(repair)
        message = " ".join(str(call) for call in printed.call_args_list)
        self.assertIn("repair", message.lower())
        self.assertNotIn(API_KEY, message)
        self.assertNotIn(API_KEY, "\n".join(logs.output))
        self.assertNotIn(stored["api_key_enc"], "\n".join(logs.output))

    def test_load_without_row_needs_setup_not_repair(self):
        db = _Db(None)
        with patch("discovery.platform_web.connect", return_value=db):
            model, repair = load_stored_model()
        self.assertIsNone(model)
        self.assertFalse(repair)

    def test_main_issues_setup_token_only_when_settings_can_be_created(self):
        captured = {}

        class FakeServer:
            def __init__(self, address, **kwargs):
                captured["setup_token"] = kwargs["setup_token"]
                captured["model"] = kwargs["model"]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def serve_forever(self):
                return None

        @contextmanager
        def no_health(_port):
            yield SimpleNamespace()

        with patch("discovery.platform_web.environment_model", return_value=None), patch(
            "discovery.platform_web.load_stored_model", return_value=(None, False)
        ), patch("discovery.platform_web.PlatformServer", FakeServer), patch(
            "discovery.platform_web.platform_health_server", no_health
        ), patch("builtins.print"):
            main()
        self.assertTrue(captured["setup_token"])

        captured.clear()
        with patch("discovery.platform_web.environment_model", return_value=None), patch(
            "discovery.platform_web.load_stored_model", return_value=(None, True)
        ), patch("discovery.platform_web.PlatformServer", FakeServer), patch(
            "discovery.platform_web.platform_health_server", no_health
        ), patch("builtins.print"):
            main()
        self.assertIsNone(captured["setup_token"])
        self.assertIsNone(captured["model"])

    def test_main_migrates_plaintext_while_using_environment_model(self):
        env_model = SimpleNamespace(_api_key="env-key")
        db = _Db({"settings": {"endpoint": ENDPOINT, "model": MODEL, "api_key": API_KEY}})
        captured = {}

        class FakeServer:
            def __init__(self, address, **kwargs):
                captured["setup_token"] = kwargs["setup_token"]
                captured["model"] = kwargs["model"]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def serve_forever(self):
                return None

        @contextmanager
        def no_health(_port):
            yield SimpleNamespace()

        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}), patch(
            "discovery.platform_web.environment_model", return_value=env_model
        ), patch("discovery.platform_web.connect", return_value=db), patch(
            "discovery.platform_web.PlatformServer", FakeServer
        ), patch("discovery.platform_web.platform_health_server", no_health), patch(
            "builtins.print"
        ):
            main()
        self.assertIs(captured["model"], env_model)
        self.assertIsNone(captured["setup_token"])
        updates = [params for query, params in db.calls if "UPDATE" in query]
        self.assertEqual(len(updates), 1)
        stored = updates[0][0].obj
        self.assertNotIn("api_key", stored)
        self.assertIn("api_key_enc", stored)
