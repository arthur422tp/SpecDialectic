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


def provision_account(email, password, workspace):
    email = email.strip().lower()
    if not email or len(email) > 254:
        raise ValueError("Provide an email of up to 254 characters")
    with connect() as db:
        row = db.execute("SELECT id FROM workspaces WHERE name = %s FOR UPDATE", (workspace,)).fetchone()
        if row is None:
            raise ValueError("Workspace does not exist. Create it with create-workspace.")
        if password is not None:
            if not 12 <= len(password) <= 256:
                raise ValueError("Provide a password of 12–256 characters")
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
    for name in ("add-user", "add-member", "promote-admin"):
        command = commands.add_parser(name)
        command.add_argument("email")
        command.add_argument("--workspace", required=True)
    args = parser.parse_args()
    try:
        if args.command == "migrate":
            migrate()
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


if __name__ == "__main__":
    main()
