"""
create_user.py

Creates or updates a dashboard login. Run from project root.

The password is typed at a hidden prompt and stored only as a hash — it is
never written to a file, never logged, never passed as a CLI argument
(which would land in your shell history).

Idempotent: if the email already exists, offers to reset that user's
password / role instead of creating a duplicate.

Whichever database the dashboard is pointed at (Turso if TURSO_DATABASE_URL
and TURSO_AUTH_TOKEN are set, otherwise local SQLite) is the one written to,
so the user you create here is the user you log in with.

USAGE:
  python create_user.py
"""

import os
import sys
import getpass

from database.db import engine, get_db_session
from database.models import Base
from database.auth_models import User


MIN_PASSWORD_LEN = 10


def prompt_password() -> str:
    while True:
        pw1 = getpass.getpass("Password (min 10 chars, hidden): ")
        if len(pw1) < MIN_PASSWORD_LEN:
            print(f"  Too short — need at least {MIN_PASSWORD_LEN} characters.\n")
            continue
        pw2 = getpass.getpass("Confirm password: ")
        if pw1 != pw2:
            print("  Passwords did not match. Try again.\n")
            continue
        return pw1


def main():
    target = "Turso (cloud)" if os.environ.get("TURSO_DATABASE_URL") else "local SQLite"
    print(f"Target database: {target}")
    print(f"Engine URL: {engine.url}\n")

    # Make sure the users table exists before we touch it.
    Base.metadata.create_all(bind=engine)

    email = input("Email: ").strip().lower()
    if not email or "@" not in email:
        print("ERROR: that doesn't look like an email address.")
        sys.exit(1)

    db = get_db_session()
    try:
        existing = db.query(User).filter(User.email == email).first()

        if existing:
            print(f"\nUser already exists: {existing!r}")
            answer = input("Reset this user's password? [y/N]: ").strip().lower()
            if answer != "y":
                print("No changes made.")
                return

            existing.set_password(prompt_password())
            existing.active = True
            db.commit()
            print(f"\nOK — password reset for {email} (role={existing.role}).")
            return

        role = input("Role [admin/user] (default admin): ").strip().lower() or "admin"
        if role not in ("admin", "user"):
            print("ERROR: role must be 'admin' or 'user'.")
            sys.exit(1)

        user = User(email=email, role=role, active=True)
        user.set_password(prompt_password())

        db.add(user)
        db.commit()

        total = db.query(User).count()
        print(f"\nOK — created {email} with role '{role}'.")
        print(f"Total users in database: {total}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
