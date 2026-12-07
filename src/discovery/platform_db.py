"""Database migrations and account provisioning for the Compose platform."""

import argparse
import base64
import getpass
import hashlib
import hmac
import os
import secrets
import threading
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .checkpointing import postgres_dsn

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
_pool = None
_pool_guard = threading.Lock()


def get_pool():
    global _pool
    with _pool_guard:
        if _pool is None:
            _pool = ConnectionPool(
                min_size=0,
                max_size=16,
                timeout=5.0,
                kwargs={"row_factory": dict_row, "connect_timeout": 5},
                open=True,
            )
        return _pool


def close_pool():
    global _pool
    with _pool_guard:
        pool = _pool
        _pool = None
    if pool is not None:
        pool.close()


@contextmanager
def pool_connection():
    with get_pool().connection() as connection:
        yield connection


def connect():
    return pool_connection()


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


SCRYPT_LN = 17
SCRYPT_R = 8
SCRYPT_P = 1
LEGACY_N = 16384
# OpenSSL's default scrypt cap is below 128*N*r bytes at N=2^17.
SCRYPT_MAXMEM = 256 * 1024 * 1024


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode().rstrip("=")


def _b64decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.b64decode(data + pad, validate=True)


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
        maxmem=SCRYPT_MAXMEM,
    )
    return f"$scrypt$ln={SCRYPT_LN},r={SCRYPT_R},p={SCRYPT_P}${_b64(salt_bytes)}${_b64(digest)}"


def _parse_phc(encoded):
    # $scrypt$ln=17,r=8,p=1$salt$digest — malformed input returns None, never raises.
    try:
        parts = encoded.split("$")
        if len(parts) != 5 or parts[1] != "scrypt":
            return None
        params = {}
        for piece in parts[2].split(","):
            key, value = piece.split("=", 1)
            params[key] = value
        return (
            int(params["ln"]),
            int(params["r"]),
            int(params["p"]),
            _b64decode(parts[3]),
            parts[4],
        )
    except (ValueError, KeyError, TypeError):
        return None


def verify_password(password, encoded):
    try:
        if not isinstance(password, str) or not isinstance(encoded, str):
            return False
        if encoded.startswith("$scrypt$"):
            parsed = _parse_phc(encoded)
            if parsed is None:
                return False
            ln, r, p, salt, digest_b64 = parsed
            digest = hashlib.scrypt(
                password.encode(), salt=salt, n=2**ln, r=r, p=p, maxmem=SCRYPT_MAXMEM,
            )
            return hmac.compare_digest(_b64(digest), digest_b64)
        if ":" not in encoded:
            return False
        salt_hex, digest_hex = encoded.split(":", 1)
        digest = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt_hex), n=LEGACY_N, r=8, p=1,
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError, OverflowError):
        return False


def password_needs_rehash(encoded):
    if not isinstance(encoded, str) or not encoded.startswith("$scrypt$"):
        return True
    parsed = _parse_phc(encoded)
    if parsed is None:
        return True
    ln, r, p, _, _ = parsed
    return (ln, r, p) != (SCRYPT_LN, SCRYPT_R, SCRYPT_P)


def setup_checkpoint_tables():
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(postgres_dsn() or "") as saver:
        saver.setup()


def migrate():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(481602)")
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY)")
        for path in sorted(MIGRATIONS.glob("*.sql")):
            result = db.execute(
                "SELECT 1 FROM schema_migrations WHERE version = %s", (path.name,),
            ).fetchone()
            if result is None:
                db.execute(path.read_text())
                db.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.name,))
    setup_checkpoint_tables()


def reserve_login_attempt(db, ip, email):
    """Commit admission before password verification so concurrent requests share a limit."""
    def reserve(bucket, limit):
        return db.execute(
            """INSERT INTO login_limits VALUES (%s, now() + interval '5 minutes', 1)
               ON CONFLICT (bucket) DO UPDATE SET
                 attempts = CASE WHEN login_limits.expires_at <= now() THEN 1 ELSE login_limits.attempts + 1 END,
                 expires_at = CASE WHEN login_limits.expires_at <= now()
                                   THEN EXCLUDED.expires_at ELSE login_limits.expires_at END
               WHERE login_limits.expires_at <= now() OR login_limits.attempts < %s
               RETURNING attempts""",
            (bucket, limit),
        ).fetchone() is not None

    account = token_digest(email)
    admitted = reserve(f"pair:{ip}:{account}", 5) and reserve(f"account:{account}", 20)
    if admitted:
        db.commit()
    else:
        db.rollback()
    db.execute(
        """DELETE FROM login_limits WHERE bucket IN (
               SELECT bucket FROM login_limits WHERE expires_at <= now()
               ORDER BY expires_at LIMIT 100 FOR UPDATE SKIP LOCKED
           )"""
    )
    return admitted


def create_workspace(workspace):
    with connect() as db:
        db.execute("INSERT INTO workspaces (id, name) VALUES (%s, %s)", (uuid4(), workspace))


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
            return
        db.execute("DELETE FROM login_sessions WHERE account_id = %s", (row["id"],))


def provision_account(email, password, workspace):
    email = email.strip().lower()
    if not email or len(email) > 254:
        raise ValueError("Provide an email of up to 254 characters")
    with connect() as db:
        row = db.execute("SELECT id FROM workspaces WHERE name = %s FOR UPDATE", (workspace,)).fetchone()
        if row is None:
            raise ValueError("Workspace does not exist. Create it with create-workspace.")
        if password is not None:
            validate_password(password)
            db.execute(
                "INSERT INTO accounts (id, email, password_hash) VALUES (%s, %s, %s)",
                (uuid4(), email, password_hash(password)),
            )
        member = db.execute(
            """INSERT INTO workspace_members (workspace_id, account_id, is_admin)
               SELECT %s, a.id, NOT EXISTS (SELECT 1 FROM workspace_members WHERE workspace_id = %s)
               FROM accounts a WHERE a.email = %s
               ON CONFLICT (workspace_id, account_id) DO NOTHING RETURNING account_id""",
            (row["id"], row["id"], email),
        ).fetchone()
        if member is None and db.execute("SELECT 1 FROM accounts WHERE email = %s", (email,)).fetchone() is None:
            raise ValueError("Account does not exist. Create it with add-user.")


def set_workspace_admin(email, workspace):
    with connect() as db:
        result = db.execute(
            """UPDATE workspace_members m SET is_admin = true FROM accounts a, workspaces w
               WHERE m.account_id = a.id AND m.workspace_id = w.id AND a.email = %s AND w.name = %s""",
            (email.strip().lower(), workspace),
        )
        if not result.rowcount:
            raise ValueError("Account is not a member of that workspace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("create-workspace").add_argument("workspace")
    for name in ("change-password", "disable-user"):
        commands.add_parser(name).add_argument("email")
    for name in ("add-user", "add-member", "promote-admin"):
        command = commands.add_parser(name)
        command.add_argument("email")
        command.add_argument("--workspace", required=True)
    args = parser.parse_args()
    try:
        if args.command == "migrate":
            migrate()
        elif args.command == "change-password":
            password = os.environ.get("PLATFORM_NEW_PASSWORD") or getpass.getpass("New password: ")
            change_account_password(args.email, password)
        elif args.command == "disable-user":
            disable_account(args.email)
        elif not args.workspace.strip():
            parser.error("Provide a workspace name")
        elif args.command == "create-workspace":
            create_workspace(args.workspace)
        elif args.command == "promote-admin":
            set_workspace_admin(args.email, args.workspace)
        else:
            password = None
            if args.command == "add-user":
                password = os.environ.get("PLATFORM_NEW_PASSWORD") or getpass.getpass("New password: ")
            provision_account(args.email, password, args.workspace)
    except (ValueError, psycopg.errors.UniqueViolation) as error:
        parser.error(str(error) if isinstance(error, ValueError) else "Account or workspace already exists")
    finally:
        close_pool()


if __name__ == "__main__":
    main()
