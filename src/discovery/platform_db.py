"""Database migrations and account provisioning for the Compose platform."""

import argparse
import getpass
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row


MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def connect():
    return psycopg.connect(row_factory=dict_row, connect_timeout=5)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def verify_password(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(":", 1)[0]), encoded)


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


def provision_account(email, password, workspace):
    email = email.strip().lower()
    if not email or len(email) > 254 or not 12 <= len(password) <= 256 or not workspace.strip():
        raise ValueError("Provide an email, workspace, and a password of 12–256 characters")
    with connect() as db:
        db.execute(
            "INSERT INTO workspaces (id, name) VALUES (%s, %s) ON CONFLICT (name) DO NOTHING",
            (uuid4(), workspace),
        )
        db.execute(
            "INSERT INTO accounts (id, email, password_hash) VALUES (%s, %s, %s)",
            (uuid4(), email, password_hash(password)),
        )
        row = db.execute("SELECT id FROM workspaces WHERE name = %s FOR UPDATE", (workspace,)).fetchone()
        db.execute(
            """INSERT INTO workspace_members (workspace_id, account_id, is_admin)
               SELECT %s, a.id, NOT EXISTS (SELECT 1 FROM workspace_members WHERE workspace_id = %s)
               FROM accounts a WHERE a.email = %s""",
            (row["id"], row["id"], email),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    user = commands.add_parser("add-user")
    user.add_argument("email")
    user.add_argument("--workspace", required=True)
    args = parser.parse_args()
    if args.command == "migrate":
        migrate()
    else:
        try:
            password = os.environ.get("PLATFORM_NEW_PASSWORD") or getpass.getpass("New password: ")
            provision_account(args.email, password, args.workspace)
        except (ValueError, psycopg.errors.UniqueViolation) as error:
            parser.error(str(error) if isinstance(error, ValueError) else "Account already exists")


if __name__ == "__main__":
    main()
