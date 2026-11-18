"""
apply_auth_patch.py

Wires Flask-Login into dashboard/app.py automatically, so no hand-editing.

Does three things:
  1. Adds the auth imports + login_manager.init_app + blueprint registration
     immediately after `app.secret_key = ...`
  2. Replaces the no-op `ensure_db()` before_request with `require_login()`,
     which protects EVERY route in one shot.
  3. Adds gunicorn + sqlalchemy-libsql to requirements.txt (needed on Render).

Safe:
  - Backs up dashboard/app.py to dashboard/app.py.bak before touching it.
  - Idempotent: detects an already-patched file and exits without changes.
  - Verifies the result and restores the backup automatically if the patched
    file fails to parse as valid Python.

USAGE (from project root):
  python apply_auth_patch.py
"""

import ast
import re
import shutil
import sys
from pathlib import Path

APP_PATH = Path("dashboard/app.py")
REQ_PATH = Path("requirements.txt")

AUTH_WIRING = '''
# --- authentication (added by apply_auth_patch.py) ---
from flask_login import current_user
from dashboard.auth import login_manager, auth_bp

login_manager.init_app(app)
app.register_blueprint(auth_bp)
'''

REQUIRE_LOGIN = '''@app.before_request
def require_login():
    """Protects every route. Auth pages and static files stay public."""
    if request.endpoint in (None, "static"):
        return
    if request.endpoint.startswith("auth."):
        return
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.path))
'''


def fail(msg):
    print(f"ERROR: {msg}")
    sys.exit(1)


def main():
    if not APP_PATH.exists():
        fail(f"{APP_PATH} not found. Run this from the project root.")

    original = APP_PATH.read_text(encoding="utf-8")

    if "require_login" in original and "login_manager.init_app" in original:
        print("Already patched — no changes made.")
        return

    backup = APP_PATH.with_suffix(".py.bak")
    shutil.copy2(APP_PATH, backup)
    print(f"Backup written: {backup}")

    patched = original

    # --- 1. insert auth wiring after app.secret_key = ... ---
    if "login_manager.init_app" not in patched:
        m = re.search(r"^app\.secret_key\s*=.*$", patched, flags=re.MULTILINE)
        if not m:
            fail("Could not find the `app.secret_key = ...` line in app.py.")
        insert_at = m.end()
        patched = patched[:insert_at] + "\n" + AUTH_WIRING + patched[insert_at:]
        print("  [+] auth imports, login_manager.init_app, blueprint registered")

    # --- 2. replace the ensure_db before_request with require_login ---
    ensure_db_pattern = re.compile(
        r"@app\.before_request\s*\ndef\s+ensure_db\s*\(\s*\)\s*:\s*\n(?:[ \t]+.*\n?)*?(?=\n*(?:@app\.|def\s|\Z))",
        flags=re.MULTILINE,
    )
    if ensure_db_pattern.search(patched):
        patched = ensure_db_pattern.sub(REQUIRE_LOGIN + "\n\n", patched, count=1)
        print("  [+] ensure_db() replaced with require_login()")
    elif "def require_login" not in patched:
        # No ensure_db to replace — append the guard instead.
        patched = patched.rstrip() + "\n\n\n" + REQUIRE_LOGIN
        print("  [+] require_login() appended (no ensure_db found)")

    # --- 3. verify it still parses, restore backup if not ---
    try:
        ast.parse(patched)
    except SyntaxError as e:
        shutil.copy2(backup, APP_PATH)
        fail(f"Patched file failed to parse ({e}). Original restored from backup.")

    APP_PATH.write_text(patched, encoding="utf-8")

    # --- 4. requirements for Render ---
    if REQ_PATH.exists():
        req = REQ_PATH.read_text(encoding="utf-8")
        additions = []
        if "gunicorn" not in req:
            additions.append("gunicorn==23.0.0")
        if "sqlalchemy-libsql" not in req:
            additions.append("sqlalchemy-libsql==0.2.0")
        if additions:
            block = "\n# Deployment (Render)\n" + "\n".join(additions) + "\n"
            REQ_PATH.write_text(req.rstrip() + "\n" + block, encoding="utf-8")
            print(f"  [+] requirements.txt: added {', '.join(additions)}")
        else:
            print("  [=] requirements.txt already has deployment packages")

    # --- 5. report ---
    final = APP_PATH.read_text(encoding="utf-8")
    checks = {
        "login_manager.init_app(app)": "login_manager.init_app(app)" in final,
        "app.register_blueprint(auth_bp)": "app.register_blueprint(auth_bp)" in final,
        "def require_login()": "def require_login" in final,
        "current_user imported": "from flask_login import current_user" in final,
        "no leftover ensure_db": "def ensure_db" not in final,
    }
    print("\n--- verification ---")
    for name, ok in checks.items():
        print(f"  [{'OK ' if ok else 'MISSING'}] {name}")

    if all(checks.values()):
        print("\nPatch applied. Restart Flask, then load http://127.0.0.1:5000")
        print("You should be redirected to the login page.")
    else:
        print(f"\nSomething is missing. Restore with:  copy {backup} {APP_PATH}")


if __name__ == "__main__":
    main()
