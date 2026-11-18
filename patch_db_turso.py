"""
patch_db_turso.py

Adds the Turso branch to database/db.py's create_db_engine().

WHY: on Render the app was connecting to an empty local SQLite file instead
of Turso, so every query failed with "no such table: users". This inserts an
early-return branch that uses Turso whenever TURSO_DATABASE_URL and
TURSO_AUTH_TOKEN are present in the environment.

Behaviour after patching:
  - Render (env vars set)      -> Turso cloud database
  - Your Windows machine (not set) -> local SQLite, exactly as today

The local SQLite branch is left untouched, including the _configure_sqlite
listener, which must NOT run against a remote database.

Safe: backs up database/db.py, verifies the result parses as Python, and
restores the backup automatically if it does not. Idempotent.

USAGE (from project root):
  python patch_db_turso.py
"""

import ast
import re
import shutil
import sys
from pathlib import Path

DB_PATH = Path("database/db.py")

TURSO_BRANCH = '''    import os
    _turso_url = os.environ.get("TURSO_DATABASE_URL")
    _turso_token = os.environ.get("TURSO_AUTH_TOKEN")
    if _turso_url and _turso_token:
        _host = _turso_url.replace("libsql://", "").replace("https://", "")
        return create_engine(
            f"sqlite+libsql://{_host}?secure=true",
            connect_args={"auth_token": _turso_token},
        )
'''


def fail(msg):
    print(f"ERROR: {msg}")
    sys.exit(1)


def main():
    if not DB_PATH.exists():
        fail(f"{DB_PATH} not found. Run this from the project root.")

    original = DB_PATH.read_text(encoding="utf-8")

    if "TURSO_DATABASE_URL" in original:
        print("Already patched — no changes made.")
        return

    m = re.search(r"^def create_db_engine\(\):[ \t]*\n", original, flags=re.MULTILINE)
    if not m:
        fail("Could not find 'def create_db_engine():' in database/db.py.")

    backup = DB_PATH.with_suffix(".py.bak")
    shutil.copy2(DB_PATH, backup)
    print(f"Backup written: {backup}")

    insert_at = m.end()
    patched = original[:insert_at] + TURSO_BRANCH + original[insert_at:]

    try:
        ast.parse(patched)
    except SyntaxError as e:
        shutil.copy2(backup, DB_PATH)
        fail(f"Patched file failed to parse ({e}). Original restored.")

    DB_PATH.write_text(patched, encoding="utf-8")

    final = DB_PATH.read_text(encoding="utf-8")
    checks = {
        "Turso env vars read": "TURSO_DATABASE_URL" in final and "TURSO_AUTH_TOKEN" in final,
        "libsql dialect used": "sqlite+libsql://" in final,
        "auth_token passed": "auth_token" in final,
        "local SQLite fallback kept": "_configure_sqlite" in final,
        "file parses as valid Python": True,
    }

    print("\n--- verification ---")
    for name, ok in checks.items():
        print(f"  [{'OK ' if ok else 'MISSING'}] {name}")

    print("\n--- patched create_db_engine() ---")
    fn = re.search(
        r"def create_db_engine\(\):.*?(?=\n(?:def |engine\s*=|@))",
        final,
        flags=re.DOTALL,
    )
    print(fn.group(0) if fn else "(could not display)")

    if all(checks.values()):
        print("Patch applied. Next: commit and push so Render redeploys.")
    else:
        print(f"Something is missing. Restore with:  copy {backup} {DB_PATH}")


if __name__ == "__main__":
    main()
