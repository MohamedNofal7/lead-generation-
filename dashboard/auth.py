"""
dashboard/auth.py

Flask-Login wiring: login/logout routes, session handling, and the
decorators used to protect dashboard routes.

SAVE AS: dashboard/auth.py
"""

from datetime import datetime
from functools import wraps

from flask import (
    Blueprint, render_template, redirect, url_for, request, flash, abort
)
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user
)

from database.db import get_db_session
from database.auth_models import User

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to continue."
login_manager.login_message_category = "error"

auth_bp = Blueprint("auth", __name__)


@login_manager.user_loader
def load_user(user_id):
    """Called on every request to rehydrate the logged-in user from the session."""
    db = get_db_session()
    try:
        user = db.get(User, int(user_id))
        if user is not None:
            # Detach so the object stays usable after the session closes.
            db.expunge(user)
        return user
    except (TypeError, ValueError):
        return None
    finally:
        db.close()


def _safe_redirect_target(target: str) -> bool:
    """Only allow same-site relative paths, to block open-redirect attacks."""
    return bool(target) and target.startswith("/") and not target.startswith("//")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        db = get_db_session()
        try:
            user = db.query(User).filter(User.email == email).first()

            if user is not None and user.check_password(password) and user.is_active:
                user.last_login = datetime.utcnow()
                db.commit()
                db.refresh(user)
                db.expunge(user)

                login_user(user, remember=True)

                nxt = request.args.get("next")
                return redirect(nxt if _safe_redirect_target(nxt) else url_for("index"))

            # Deliberately vague: don't reveal whether the email exists.
            flash("Invalid email or password.", "error")
        finally:
            db.close()

    return render_template("login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


def admin_required(f):
    """Route decorator: logged in AND role == 'admin'. Ready for multi-user later."""
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if not getattr(current_user, "is_admin", False):
            abort(403)
        return f(*args, **kwargs)
    return wrapper
