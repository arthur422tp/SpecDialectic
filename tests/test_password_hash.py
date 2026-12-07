import unittest

from discovery.platform_db import password_hash, password_needs_rehash, verify_password


class PasswordHashTests(unittest.TestCase):
    def test_new_hash_is_phc_scrypt_ln17(self):
        encoded = password_hash("test-only-password")
        self.assertTrue(encoded.startswith("$scrypt$ln=17,r=8,p=1$"))
        self.assertTrue(verify_password("test-only-password", encoded))
        self.assertFalse(verify_password("wrong-password!!", encoded))
        self.assertFalse(password_needs_rehash(encoded))

    def test_legacy_salt_hex_still_verifies_and_needs_rehash(self):
        # Precomputed: salt=000102030405060708090a0b0c0d0e0f, password=test-only-password, n=16384,r=8,p=1
        from hashlib import scrypt

        salt = bytes(range(16))
        digest = scrypt(b"test-only-password", salt=salt, n=16384, r=8, p=1)
        legacy = f"{salt.hex()}:{digest.hex()}"
        self.assertTrue(verify_password("test-only-password", legacy))
        self.assertTrue(password_needs_rehash(legacy))


if __name__ == "__main__":
    unittest.main()
