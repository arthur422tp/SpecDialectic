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

    def test_malformed_phc_verifies_false_and_needs_rehash(self):
        samples = (
            "$scrypt$not-a-param$!!!!$abcd",
            "$scrypt$ln=no,r=8,p=1$aa$bb",
            "$scrypt$ln=17,r=8,p=1$****$abcd",
            "$scrypt$ln=17$",
        )
        for encoded in samples:
            with self.subTest(encoded=encoded):
                self.assertFalse(verify_password("test-only-password", encoded))
                self.assertTrue(password_needs_rehash(encoded))

    def test_wrong_cost_params_need_rehash(self):
        encoded = "$scrypt$ln=16,r=8,p=1$AA$BB"
        self.assertTrue(password_needs_rehash(encoded))
        self.assertFalse(verify_password("test-only-password", encoded))

    def test_digest_length_mismatch_verifies_false(self):
        encoded = password_hash("test-only-password")
        chopped = encoded[:-1]
        self.assertFalse(verify_password("test-only-password", chopped))
        self.assertFalse(password_needs_rehash(chopped))

    def test_change_password_helper_rejects_short_password(self):
        from discovery.platform_db import validate_password

        with self.assertRaises(ValueError):
            validate_password("short")
        validate_password("x" * 12)
        validate_password("x" * 256)
        with self.assertRaises(ValueError):
            validate_password("x" * 257)


if __name__ == "__main__":
    unittest.main()
