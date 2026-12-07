import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet

from discovery.errors import UserInputError
from discovery.settings_crypto import decrypt_model_settings, encrypt_model_settings


class SettingsCryptoTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode()
        self.plain = {
            "endpoint": "https://model.example.invalid/v1/chat/completions",
            "model": "test-model",
            "api_key": "secret-key",
        }

    def test_round_trip_with_key(self):
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}, clear=False):
            stored = encrypt_model_settings(self.plain)
            self.assertNotIn("api_key", stored)
            self.assertIn("api_key_enc", stored)
            self.assertEqual(decrypt_model_settings(stored), self.plain)

    def test_reject_encrypt_without_key_when_api_key_present(self):
        env = {k: v for k, v in os.environ.items() if k != "PLATFORM_SETTINGS_KEY"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(UserInputError):
                encrypt_model_settings(self.plain)

    def test_empty_api_key_without_master_key(self):
        env = {k: v for k, v in os.environ.items() if k != "PLATFORM_SETTINGS_KEY"}
        with patch.dict(os.environ, env, clear=True):
            stored = encrypt_model_settings({**self.plain, "api_key": ""})
            self.assertEqual(stored, {"endpoint": self.plain["endpoint"], "model": self.plain["model"]})
            self.assertEqual(
                decrypt_model_settings(stored),
                {"endpoint": self.plain["endpoint"], "model": self.plain["model"], "api_key": ""},
            )

    def test_lazy_plain_api_key_decrypt_requires_key_to_reencrypt_path(self):
        with patch.dict(os.environ, {"PLATFORM_SETTINGS_KEY": self.key}, clear=False):
            self.assertEqual(decrypt_model_settings(self.plain), self.plain)


if __name__ == "__main__":
    unittest.main()
