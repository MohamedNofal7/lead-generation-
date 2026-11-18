"""
create_turso_user.py

Creates a dashboard login directly on Turso, using the raw `libsql` client
instead of SQLAlchemy.

WHY THIS EXISTS: sqlalchemy-libsql needs a Rust toolchain to build on
Windows and won't install there. It installs fine on Linux (Render), so the
dashboard in production uses SQLAlchemy normally. This script is the local
Windows escape hatch for provisioning users on the cloud DB.

The password is typed at a hidden prompt and stored only as a werkzeug hash
(the same format dashboard/auth.py verifies against). Never written to a
file, never logged, never passed as a CLI argument.

Idempotent: re-running for an existing email offers a password reset instead
of creating a duplicate.

REQUIRES:
  pip install libsql werkzeug
  $env:TURSO_DATABASE_URL / $env:TURSO_AUTH_TOKEN set in this window.

USAGE:
  python create_turso_user.py
"""

import os
import sys
import getpass
from datetime import datetime

import libsql
from werkzeug.security import generate_password_hash


MIN_PASSWORD_LEN = 10

# Must match database/auth_models.py exactly, or the dashboard won't read it.
CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL,
    last_login DATETIME
)
"""

CREATE_EMAIL_INDEX = "CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"


def prompt_password() -> str:
    while True:
        pw1 = getpass.getpass(f"Password (min {MIN_PASSWORD_LEN} chars, hidden): ")
        if len(pw1) < MIN_PASSWORD_LEN:
            print(f"  Too short — need at least {MIN_PASSWORD_LEN} characters.\n")
            continue
        pw2 = getpass.getpass("Confirm password: ")
        if pw1 != pw2:
            print("  Passwords did not match. Try again.\n")
            continue
        return pw1


def main():
    url = os.environ.get("TURSO_DATABASE_URL")
    token = os.environ.get("TURSO_AUTH_TOKEN")

    if not url or not token:
        print("ERROR: TURSO_DATABASE_URL and TURSO_AUTH_TOKEN must be set.")
        print("This script only writes to Turso — it will not touch your local DB.")
        sys.exit(1)

    print(f"Target: {url}\n")

    conn = libsql.connect(database=url, auth_token=token)
    conn.execute(CREATE_USERS_TABLE)
    conn.execute(CREATE_EMAIL_INDEX)
    conn.commit()

    email = input("Email: ").strip().lower()
    if not email or "@" not in email:
        print("ERROR: that doesn't look like an email address.")
        sys.exit(1)

    existing = conn.execute(
        "SELECT id, role FROM users WHERE email = ?", (email,)
    ).fetchall()

    if existing:
        user_id, role = existing[0][0], existing[0][1]
        print(f"\nUser already exists: {email} (id={user_id}, role={role})")
        if input("Reset this user's password? [y/N]: ").strip().lower() != "y":
            print("No changes made.")
            return

        pw_hash = generate_password_hash(prompt_password())
        conn.execute(
            "UPDATE users SET password_hash = ?, is_active = 1 WHERE id = ?",
            (pw_hash, user_id),
        )
        conn.commit()
        print(f"\nOK — password reset for {email} (role={role}).")
    else:
        role = input("Role [admin/user] (default admin): ").strip().lower() or "admin"
        if role not in ("admin", "user"):
            print("ERROR: role must be 'admin' or 'user'.")
            sys.exit(1)

        pw_hash = generate_password_hash(prompt_password())
        conn.execute(
            """INSERT INTO users (email, password_hash, role, is_active, created_at)
               VALUES (?, ?, ?, 1, ?)""",
            (email, pw_hash, role, datetime.utcnow().isoformat(sep=" ", timespec="seconds")),
        )
        conn.commit()
        print(f"\nOK — created {email} with role '{role}'.")

    rows = conn.execute("SELECT email, role, is_active FROM users ORDER BY id").fetchall()
    print(f"\nUsers on Turso ({len(rows)}):")
    for r in rows:
        print(f"  {r[0]}  role={r[1]}  active={bool(r[2])}")


if __name__ == "__main__":
    main()
