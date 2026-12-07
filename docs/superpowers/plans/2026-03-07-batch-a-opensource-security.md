# Batch A Open-Source Security Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Land P0 open-source/security items: MIT license, installable `specdialectic` package, README maturity statement, Fernet-encrypted API keys, PHC scrypt passwords, and minimal account lifecycle.

**Architecture:** Keep business data in Postgres. Encrypt only `api_key` at rest via `PLATFORM_SETTINGS_KEY` (Fernet). Upgrade password hashing in `platform_db` with PHC strings and lazy rehash on login. Account disable/change-password/logout-all sit beside existing login session handling in `platform_web` and CLI.

**Tech Stack:** Python 3.11, unittest, psycopg, cryptography (Fernet), hatchling, uv, existing stdlib HTTP platform server.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-03-07-batch-a-opensource-security-design.md`
- Do **not** change LangGraph topology, checkpointer, or `lookup_offer` in this plan
- Follow existing **unittest** style (`tests/test_*.py`), not pytest fixtures
- Password length remains **12–256** characters
- Disabled-account login uses the **same** 401 message as bad password: `帳號或密碼不正確。`
- Empty `api_key` may be stored without `PLATFORM_SETTINGS_KEY`; non-empty key requires it
- Commit after each task; push all Batch A commits to origin when the plan is complete
- Commit message style: short imperative sentences (see recent `git log`)

## File map

| File | Responsibility |
|---|---|
| `LICENSE` | MIT text |
| `pyproject.toml` / `uv.lock` | Package name, hatchling, scripts, `cryptography` |
| `migrations/006_account_security.sql` | `accounts.disabled_at` |
| `src/discovery/platform_db.py` | PHC scrypt, verify+needs_rehash, change/disable CLI |
| `src/discovery/settings_crypto.py` | Encrypt/decrypt model settings dict |
| `src/discovery/platform_web.py` | Login rehash/disable check; setup encrypt; change_password; logout_all; load decrypt |
| `src/discovery/model_setup.py` | Unchanged contract for plaintext in-memory settings |
| `README.md` | Maturity statement (zh + en) |
| `.env.template` / `docs/DEVELOPMENT.md` | `PLATFORM_SETTINGS_KEY` + account CLI/API docs |
| `tests/test_password_hash.py` | Unit tests for hash/verify/rehash |
| `tests/test_settings_crypto.py` | Unit tests for encrypt/decrypt/reject |
| `tests/test_platform_postgres.py` | Integration asserts for encrypted settings + lifecycle (opt-in) |
| `Dockerfile` | Keep working after package rename; `uv sync` installs project |

---

### Task 1: PHC scrypt password hashing

**Files:**
- Modify: `src/discovery/platform_db.py`
- Create: `tests/test_password_hash.py`

**Interfaces:**
- Consumes: stdlib `hashlib.scrypt`, `hmac`, `secrets`, `base64`
- Produces:
  - `password_hash(password: str, salt: str | None = None) -> str` — always PHC with `ln=17,r=8,p=1`
  - `verify_password(password: str, encoded: str) -> bool` — accepts legacy `salt_hex:digest_hex` (n=16384) and PHC
  - `password_needs_rehash(encoded: str) -> bool` — True for legacy or wrong params

- [ ] **Step 1: Write the failing tests**

Create `tests/test_password_hash.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONPATH=src uv run --locked python -m unittest tests.test_password_hash -v`

Expected: FAIL — `password_needs_rehash` missing and/or new hashes still `salt:hex` / wrong cost.

- [ ] **Step 3: Minimal implementation in `platform_db.py`**

Replace `password_hash` / `verify_password` and add `password_needs_rehash`:

```python
import base64

SCRYPT_LN = 17
SCRYPT_R = 8
SCRYPT_P = 1
LEGACY_N = 16384


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode().rstrip("=")


def _b64decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.b64decode(data + pad)


def password_hash(password, salt=None):
    if salt is None:
        salt_bytes = secrets.token_bytes(16)
    elif isinstance(salt, str) and salt.startswith("$scrypt$"):
        raise ValueError("Pass salt bytes via token_bytes path only")
    else:
        # allow hex salt only for tests/internal; production always passes None
        salt_bytes = bytes.fromhex(salt) if len(salt) == 32 and all(c in "0123456789abcdef" for c in salt) else _b64decode(salt)
    digest = hashlib.scrypt(
        password.encode(), salt=salt_bytes, n=2**SCRYPT_LN, r=SCRYPT_R, p=SCRYPT_P,
    )
    return f"$scrypt$ln={SCRYPT_LN},r={SCRYPT_R},p={SCRYPT_P}${_b64(salt_bytes)}${_b64(digest)}"


def _parse_phc(encoded):
    # $scrypt$ln=17,r=8,p=1$salt$digest
    parts = encoded.split("$")
    if len(parts) != 5 or parts[1] != "scrypt":
        return None
    params = dict(piece.split("=", 1) for piece in parts[2].split(","))
    return int(params["ln"]), int(params["r"]), int(params["p"]), _b64decode(parts[3]), parts[4]


def verify_password(password, encoded):
    if encoded.startswith("$scrypt$"):
        parsed = _parse_phc(encoded)
        if parsed is None:
            return False
        ln, r, p, salt, digest_b64 = parsed
        digest = hashlib.scrypt(password.encode(), salt=salt, n=2**ln, r=r, p=p)
        return hmac.compare_digest(_b64(digest), digest_b64)
    if ":" not in encoded:
        return False
    salt_hex, digest_hex = encoded.split(":", 1)
    try:
        digest = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt_hex), n=LEGACY_N, r=8, p=1,
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def password_needs_rehash(encoded):
    if not encoded.startswith("$scrypt$"):
        return True
    parsed = _parse_phc(encoded)
    if parsed is None:
        return True
    ln, r, p, _, _ = parsed
    return (ln, r, p) != (SCRYPT_LN, SCRYPT_R, SCRYPT_P)
```

Simplify `password_hash` so the public API only takes `password` (optional salt unused externally)—keep signature `password_hash(password, salt=None)` but when `salt` is hex (16 bytes), use it only to support deterministic tests if needed. Prefer: always generate salt when `salt is None`; for unit tests do not rely on salt param—tests above do not need it.

Keep `DUMMY_PASSWORD_HASH = password_hash(...)` callers working (they call with one arg).

- [ ] **Step 4: Run tests to verify they pass**

Run: `PYTHONPATH=src uv run --locked python -m unittest tests.test_password_hash -v`

Expected: OK

- [ ] **Step 5: Commit**

```bash
git add src/discovery/platform_db.py tests/test_password_hash.py
git commit -m "$(cat <<'EOF'
feat: use PHC scrypt password hashes with legacy verify

Raise cost to N=2^17 and keep old salt:hex hashes verifiable for login rehash.
EOF
)"
```

---

### Task 2: Settings encryption helpers

**Files:**
- Create: `src/discovery/settings_crypto.py`
- Create: `tests/test_settings_crypto.py`
- Modify: `pyproject.toml` (add `cryptography>=44,<47` or current stable upper bound)
- Run: `uv lock` after dependency change

**Interfaces:**
- Consumes: `cryptography.fernet.Fernet`, `os.environ["PLATFORM_SETTINGS_KEY"]`
- Produces:
  - `encrypt_model_settings(settings: dict) -> dict` — input has `endpoint`, `model`, `api_key`; output has `endpoint`, `model`, and `api_key_enc` iff key non-empty
  - `decrypt_model_settings(stored: dict) -> dict` — returns `endpoint`, `model`, `api_key` for `make_model`
  - Raises `UserInputError` (from `discovery.errors`) with Chinese messages on missing key / decrypt failure

- [ ] **Step 1: Add dependency and failing tests**

In `pyproject.toml` dependencies list add: `"cryptography>=44,<47",`

Create `tests/test_settings_crypto.py`:

```python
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
```

- [ ] **Step 2: Lock dependency and run failing tests**

```bash
uv lock
PYTHONPATH=src uv run python -m unittest tests.test_settings_crypto -v
```

Expected: FAIL — `ModuleNotFoundError: discovery.settings_crypto` (after lock succeeds).

- [ ] **Step 3: Implement `settings_crypto.py`**

```python
"""Encrypt platform model API keys at rest."""

import os

from cryptography.fernet import Fernet, InvalidToken

from .errors import UserInputError


def _fernet():
    raw = os.environ.get("PLATFORM_SETTINGS_KEY")
    if not raw:
        return None
    try:
        return Fernet(raw.encode() if isinstance(raw, str) else raw)
    except (ValueError, TypeError, Exception):
        raise UserInputError("PLATFORM_SETTINGS_KEY 無效，請重新產生 Fernet 金鑰。") from None


def encrypt_model_settings(settings):
    endpoint, model, api_key = settings["endpoint"], settings["model"], settings.get("api_key", "")
    if not api_key:
        return {"endpoint": endpoint, "model": model}
    fernet = _fernet()
    if fernet is None:
        raise UserInputError("請設定 PLATFORM_SETTINGS_KEY 後再儲存 API 金鑰。")
    return {
        "endpoint": endpoint,
        "model": model,
        "api_key_enc": fernet.encrypt(api_key.encode()).decode(),
    }


def decrypt_model_settings(stored):
    endpoint, model = stored["endpoint"], stored["model"]
    if "api_key_enc" in stored:
        fernet = _fernet()
        if fernet is None:
            raise UserInputError("請設定 PLATFORM_SETTINGS_KEY 以載入已加密的模型設定。")
        try:
            api_key = fernet.decrypt(stored["api_key_enc"].encode()).decode()
        except InvalidToken:
            raise UserInputError("模型金鑰無法解密，請確認 PLATFORM_SETTINGS_KEY 或重新設定模型。") from None
        return {"endpoint": endpoint, "model": model, "api_key": api_key}
    if "api_key" in stored:
        return {"endpoint": endpoint, "model": model, "api_key": stored["api_key"]}
    return {"endpoint": endpoint, "model": model, "api_key": ""}
```

Narrow the bare `Exception` in `_fernet` to whatever Fernet raises for bad keys (`ValueError`).

- [ ] **Step 4: Run tests**

`PYTHONPATH=src uv run python -m unittest tests.test_settings_crypto -v`

Expected: OK

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock src/discovery/settings_crypto.py tests/test_settings_crypto.py
git commit -m "$(cat <<'EOF'
feat: encrypt platform model API keys with Fernet

Store api_key_enc under PLATFORM_SETTINGS_KEY and reject plaintext writes when a key is present.
EOF
)"
```

---

### Task 3: Wire encryption into platform setup and load

**Files:**
- Modify: `src/discovery/platform_web.py` (`setup_model`, `main` model load)
- Modify: `tests/test_platform_postgres.py` setup assertion (encrypted shape)
- Modify: `.env.template`
- Modify: `docs/DEVELOPMENT.md` (security paragraph)

**Interfaces:**
- Consumes: `encrypt_model_settings`, `decrypt_model_settings`
- Produces: DB rows never contain plaintext `api_key` for new writes; load path returns plaintext to `make_model`
- Lazy migrate: after decrypt of legacy plaintext row, if master key present, `UPDATE` to encrypted form

- [ ] **Step 1: Update failing integration expectation (and a focused unit-style patch test if preferred)**

In `tests/test_platform_postgres.py` setup block (~lines 220–230), change so setup runs **with** `PLATFORM_SETTINGS_KEY` in the environment and assert:

```python
from cryptography.fernet import Fernet
key = Fernet.generate_key().decode()
with patch.dict(os.environ, PLATFORM_SETTINGS_KEY=key):
    # ... start server and setup ...
    with connect() as db:
        saved = db.execute("SELECT settings FROM platform_model_settings").fetchone()
        self.assertNotIn("api_key", saved["settings"])
        self.assertIn("api_key_enc", saved["settings"])
        self.assertEqual(saved["settings"]["model"], "test-model")
```

Also add assertion that setup **without** key and with non-empty `api_key` returns 400 (or 503 per spec—use **400** with `UserInputError` message for consistency with other validation, mapping `UserInputError` already used in `setup_model`). Spec allows 503; prefer **400** via existing `UserInputError` handler in `setup_model` to avoid new status branches. Document this choice in the commit body if needed.

If `TEST_PLATFORM_POSTGRES` is unset locally, add a small unittest in `tests/test_settings_crypto.py` is already enough for crypto; still update the postgres test for CI when enabled.

- [ ] **Step 2: Run postgres test only if env set; otherwise rely on unit tests**

- [ ] **Step 3: Implement wiring**

In `setup_model`:

```python
from .settings_crypto import encrypt_model_settings, decrypt_model_settings

settings = model_settings(data)
model = make_model(settings)
stored = encrypt_model_settings(settings)
# INSERT Jsonb(stored) instead of settings
```

In `main` when loading from DB:

```python
plain = decrypt_model_settings(record["settings"])
model = make_model(plain)
if "api_key" in record["settings"] and plain.get("api_key"):
    # lazy migrate
    with connect() as db:
        db.execute(
            "UPDATE platform_model_settings SET settings = %s",
            (Jsonb(encrypt_model_settings(plain)),),
        )
```

Handle `UserInputError` during startup load: log warning without key material; leave `model is None` so setup token path still works when appropriate—or fail closed if encrypted row cannot be read. Prefer: if record exists but decrypt fails, log error and keep `model is None` plus print that settings need repair (do not print secrets).

Update `.env.template`:

```
# Fernet key for encrypting the shared platform API key at rest.
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
PLATFORM_SETTINGS_KEY=
```

Update `docs/DEVELOPMENT.md` multi-project section: keys are encrypted with `PLATFORM_SETTINGS_KEY`; backups without the key cannot recover the API key.

- [ ] **Step 4: Run unit tests**

`PYTHONPATH=src uv run python -m unittest tests.test_settings_crypto tests.test_password_hash -v`

- [ ] **Step 5: Commit**

```bash
git add src/discovery/platform_web.py tests/test_platform_postgres.py .env.template docs/DEVELOPMENT.md
git commit -m "$(cat <<'EOF'
feat: store and load encrypted platform model settings

Wire Fernet helpers into setup and startup, with lazy migration of plaintext rows.
EOF
)"
```

---

### Task 4: Account disable column + CLI disable/change-password

**Files:**
- Create: `migrations/006_account_security.sql`
- Modify: `src/discovery/platform_db.py` (`main` subcommands + helpers)
- Modify: `tests/test_password_hash.py` or create `tests/test_account_cli.py` for pure function validation of password length on change

**Interfaces:**
- Produces:
  - SQL: `ALTER TABLE accounts ADD COLUMN disabled_at timestamptz NULL;`
  - `change_account_password(email: str, new_password: str) -> None`
  - `disable_account(email: str) -> None` — sets `disabled_at`, deletes login_sessions
  - CLI: `change-password`, `disable-user`

- [ ] **Step 1: Write failing CLI/unit tests**

Extend tests (no Postgres required for hash; for DB helpers use skipUnless like platform tests **or** test argparse registration via `main` with mocked connect).

Minimal approach — add to `tests/test_password_hash.py`:

```python
def test_change_password_helper_rejects_short_password(self):
    from discovery.platform_db import validate_password
    with self.assertRaises(ValueError):
        validate_password("short")
```

Extract `validate_password` used by provision and change.

For disable/change with DB, extend `tests/test_platform_postgres.py` in Task 5.

- [ ] **Step 2: Run to see failure**

- [ ] **Step 3: Implement migration + helpers + CLI**

`migrations/006_account_security.sql`:

```sql
ALTER TABLE accounts ADD COLUMN disabled_at timestamptz NULL;
```

In `platform_db.py`:

```python
def validate_password(password):
    if not 12 <= len(password) <= 256:
        raise ValueError("Provide a password of 12–256 characters")


def change_account_password(email, new_password):
    email = email.strip().lower()
    validate_password(new_password)
    with connect() as db:
        row = db.execute("SELECT id FROM accounts WHERE email = %s FOR UPDATE", (email,)).fetchone()
        if row is None:
            raise ValueError("Account does not exist")
        db.execute(
            "UPDATE accounts SET password_hash = %s WHERE id = %s",
            (password_hash(new_password), row["id"]),
        )
        db.execute("DELETE FROM login_sessions WHERE account_id = %s", (row["id"],))


def disable_account(email):
    email = email.strip().lower()
    with connect() as db:
        row = db.execute(
            "UPDATE accounts SET disabled_at = now() WHERE email = %s AND disabled_at IS NULL RETURNING id",
            (email,),
        ).fetchone()
        if row is None:
            exists = db.execute("SELECT 1 FROM accounts WHERE email = %s", (email,)).fetchone()
            if exists is None:
                raise ValueError("Account does not exist")
            return  # already disabled
        db.execute("DELETE FROM login_sessions WHERE account_id = %s", (row["id"],))
```

Wire argparse: `change-password` (prompt/`PLATFORM_NEW_PASSWORD`), `disable-user`.

Refactor `provision_account` to call `validate_password`.

- [ ] **Step 4: Run unit tests**

- [ ] **Step 5: Commit**

```bash
git add migrations/006_account_security.sql src/discovery/platform_db.py tests/test_password_hash.py
git commit -m "$(cat <<'EOF'
feat: add account disable and password change CLI

Introduce disabled_at and clear login sessions when passwords change or accounts are disabled.
EOF
)"
```

---

### Task 5: Platform login rehash, disable check, change_password, logout_all APIs

**Files:**
- Modify: `src/discovery/platform_web.py` (`perform` login / new actions)
- Modify: `tests/test_platform_postgres.py` (lifecycle assertions when Postgres available)

**Interfaces:**
- Login: SELECT must include `password_hash`, `disabled_at`; reject if disabled; on success if `password_needs_rehash` then UPDATE hash
- `change_password`: requires session; body `current_password`, `new_password`; verifies current; updates hash; deletes all sessions; clears cookie
- `logout_all`: deletes all sessions for account; clears cookie

- [ ] **Step 1: Write failing integration assertions inside `exercise_platform`**

After successful logins section, add (password var already defined):

```python
# logout_all
status, payload, cleared = request("logout_all", owner)
self.assertEqual(status, 200, payload)
self.assertEqual(request("home", owner)[0], 401)
owner = login("owner@test.invalid")

# change_password
status, payload, cleared = request(
    "change_password", owner,
    current_password=password, new_password="replacement-password",
)
self.assertEqual(status, 200, payload)
self.assertEqual(request("home", owner)[0], 401)
self.assertEqual(request("login", email="owner@test.invalid", password=password)[0], 401)
password = "replacement-password"
owner = login("owner@test.invalid")

# disable via CLI helper
from discovery.platform_db import disable_account
disable_account("other@test.invalid")
self.assertEqual(request("login", email="other@test.invalid", password="test-only-password")[0], 401)
```

Note: early in the test `password = "test-only-password"`; after change_password update local `password` before further owner operations **or** place lifecycle checks at the end before wiki-heavy flow breaks. Safest: add a dedicated block at the end of the first server session, after main flow, using a fresh login.

Also fix setup section for encryption from Task 3.

- [ ] **Step 2: Run with `TEST_PLATFORM_POSTGRES=1` if DB up; else implement from unit expectations**

- [ ] **Step 3: Implement `platform_web.perform` branches**

Login changes:

```python
account = db.execute(
    "SELECT id, email, password_hash, disabled_at FROM accounts WHERE email = %s",
    (email,),
).fetchone()
valid = verify_password(password, account["password_hash"] if account else DUMMY_PASSWORD_HASH)
if not account or not valid or account["disabled_at"] is not None:
    return 401, {"error": "帳號或密碼不正確。"}, {}
if password_needs_rehash(account["password_hash"]):
    db.execute(
        "UPDATE accounts SET password_hash = %s WHERE id = %s",
        (password_hash(password), account["id"]),
    )
```

After auth for other actions, before `logout`:

```python
if action == "logout_all":
    db.execute("DELETE FROM login_sessions WHERE account_id = %s", (user,))
    return 200, {"ok": True}, {"Set_Cookie": f"platform_login=; Max-Age=0{cookie}"}
if action == "change_password":
    current, new = data.get("current_password"), data.get("new_password")
    if not isinstance(current, str) or not isinstance(new, str):
        return 400, {"error": "資料格式有誤。"}, {}
    row = db.execute("SELECT password_hash FROM accounts WHERE id = %s", (user,)).fetchone()
    if not verify_password(current, row["password_hash"]):
        return 401, {"error": "帳號或密碼不正確。"}, {}
    try:
        validate_password(new)
    except ValueError:
        return 400, {"error": "密碼須為 12–256 字元。"}, {}
    db.execute(
        "UPDATE accounts SET password_hash = %s WHERE id = %s",
        (password_hash(new), user),
    )
    db.execute("DELETE FROM login_sessions WHERE account_id = %s", (user,))
    return 200, {"ok": True}, {"Set_Cookie": f"platform_login=; Max-Age=0{cookie}"}
```

Ensure authenticated query still works: join does not need `disabled_at` for already-issued sessions; optional: treat disabled accounts as logged out by adding `AND a.disabled_at IS NULL` to session lookup so disable takes effect immediately even if session delete races.

```python
account = db.execute(
    """SELECT a.id, a.email FROM login_sessions l JOIN accounts a ON a.id = l.account_id
       WHERE l.token_hash = %s AND l.expires_at > now() AND a.disabled_at IS NULL""",
    (token_hash,),
).fetchone()
```

- [ ] **Step 4: Run tests**

`PYTHONPATH=src uv run python -m unittest discover -s tests -v`

- [ ] **Step 5: Commit**

```bash
git add src/discovery/platform_web.py tests/test_platform_postgres.py
git commit -m "$(cat <<'EOF'
feat: add logout_all, change_password, and login rehash

Reject disabled accounts, upgrade legacy hashes on login, and clear sessions on password change.
EOF
)"
```

---

### Task 6: Packaging, LICENSE, README maturity

**Files:**
- Create: `LICENSE`
- Modify: `pyproject.toml` (name, build-system, scripts, package discovery)
- Modify: `README.md`
- Modify: `Dockerfile` if needed (keep `uv sync --locked`; project install should expose package; may keep `PYTHONPATH` as belt-and-suspenders)
- Modify: `docs/DEVELOPMENT.md` CLI command names if scripts change
- Update README quick start to mention `uv run --locked python -m discovery.web` still works via package install

**Interfaces:**
- Produces package name `specdialectic`
- Scripts: `specdialectic`, `specdialectic-platform-db`

- [ ] **Step 1: Write a failing metadata test**

Create `tests/test_packaging.py`:

```python
import unittest
from pathlib import Path
import tomllib


class PackagingTests(unittest.TestCase):
    def test_pyproject_name_and_scripts(self):
        data = tomllib.loads(Path("pyproject.toml").read_text())
        self.assertEqual(data["project"]["name"], "specdialectic")
        self.assertIn("build-system", data)
        scripts = data["project"]["scripts"]
        self.assertEqual(scripts["specdialectic"], "discovery.runner:main")
        self.assertEqual(scripts["specdialectic-platform-db"], "discovery.platform_db:main")

    def test_license_file_exists(self):
        text = Path("LICENSE").read_text()
        self.assertIn("MIT License", text)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: Implement LICENSE, pyproject, README**

`pyproject.toml` final shape:

```toml
[project]
name = "specdialectic"
version = "0.1.0"
description = "AI-guided requirements discovery and RD handoff"
readme = "README.md"
requires-python = ">=3.11"
license = "MIT"
dependencies = [
    "langgraph>=1.2,<2",
    "psycopg[binary]>=3.2,<4",
    "pydantic>=2,<3",
    "cryptography>=44,<47",
]

[project.scripts]
specdialectic = "discovery.runner:main"
specdialectic-platform-db = "discovery.platform_db:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/discovery"]
```

Verify hatchling src layout: if wheel packages path wrong, use:

```toml
[tool.hatch.build.targets.wheel]
only-include = ["discovery"]

[tool.hatch.build.targets.wheel.sources]
"src/discovery" = "discovery"
```

Or standard:

```toml
[tool.hatch.build.targets.wheel]
packages = ["src/discovery"]
```

After edit run `uv lock && uv sync --locked` and `uv run python -c "import discovery"`.

MIT `LICENSE` with copyright `Copyright (c) 2026 SpecDialectic contributors` (or repo owner name if known from git: check `git log`).

README — insert after platform purpose / What SpecDialectic is for:

繁中：

```markdown
### 成熟度

此專案目前是 **pilot**。公開評估只有 2 個案例，且由 AI 代理扮演需求方；詳見 [試驗報告](docs/AI_PROXY_PILOT_2026-12-06.md)。結構化探索加獨立審查是否優於一般對話，**尚未被證據支持**。請以實驗工具視之，勿當作已驗證的生產需求平台。
```

English equivalent.

- [ ] **Step 4: Run packaging + full unit suite**

```bash
uv lock
uv sync --locked
uv run python -m unittest discover -s tests -v
```

Expected: all non-skipped tests OK.

- [ ] **Step 5: Commit**

```bash
git add LICENSE pyproject.toml uv.lock README.md docs/DEVELOPMENT.md Dockerfile tests/test_packaging.py
git commit -m "$(cat <<'EOF'
feat: add MIT license, package metadata, and maturity notice

Rename the project to specdialectic with installable entry points and document pilot limits.
EOF
)"
```

---

### Task 7: Final verification and push

- [ ] **Step 1: Run full unit suite**

```bash
uv run python -m unittest discover -s tests -v
```

Expected: green (Postgres test skipped unless env set).

- [ ] **Step 2: Optional Postgres integration**

If Compose DB available:

```bash
TEST_PLATFORM_POSTGRES=1 uv run python -m unittest tests.test_platform_postgres -v
```

- [ ] **Step 3: Spec acceptance checklist**

Walk `docs/superpowers/specs/2026-03-07-batch-a-opensource-security-design.md` §9; tick mentally or update checkboxes in a follow-up docs commit only if desired (optional).

- [ ] **Step 4: Push to origin**

```bash
git push -u origin HEAD
```

- [ ] **Step 5: Report PR URL is not required unless asked; report commit range and remote status**

---

## Spec coverage self-review

| Spec item | Task |
|---|---|
| DOC-1 LICENSE | Task 6 |
| DP-7 pyproject name/build/scripts | Task 6 |
| DOC-2 maturity | Task 6 |
| DB-1 Fernet encrypt | Tasks 2–3 |
| AU-1/AU-2 PHC + rehash | Tasks 1, 5 |
| AU-4 change/disable/logout_all | Tasks 4–5 |
| Empty api_key without master key | Task 2 |
| Commit + push | Tasks 1–6 commits; Task 7 push |
| Out of scope (LangGraph, MFA, …) | Not scheduled |

## Placeholder scan

No TBD/TODO left in task steps.

## Type consistency

- `encrypt_model_settings` / `decrypt_model_settings` naming stable across Tasks 2–3
- `password_hash` / `verify_password` / `password_needs_rehash` / `validate_password` stable across Tasks 1, 4, 5
- API actions: `change_password`, `logout_all`
