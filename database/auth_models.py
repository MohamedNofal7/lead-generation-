"""
database/auth_models.py

User model for dashboard authentication. Uses the same declarative Base as
your existing models, so init_db() / Base.metadata.create_all() creates the
users table automatically alongside the rest.

Designed for one user now, up to ~10 later: the `role` column is already
here so adding teammates is INSERT-only, no schema change.

SAVE AS: database/auth_models.py
"""

from datetime import datetime

from sqlalchemy import Column, Integer, String, Boolean, DateTime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from database.models import Base


class User(Base, UserMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    # 'admin' -> can manage users and settings; 'user' -> dashboard read access
    role = Column(String(20), nullable=False, default="user")

    # Mapped to attribute `active` because Flask-Login's UserMixin already
    # defines an `is_active` property; clashing on the name breaks login.
    active = Column("is_active", Boolean, nullable=False, default=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    # --- password handling: only ever store the hash ---

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, raw_password)

    # --- Flask-Login interface ---

    @property
    def is_active(self) -> bool:
        """Flask-Login refuses to log in a user where this is False."""
        return bool(self.active)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def __repr__(self) -> str:
        return f"<User {self.email} role={self.role} active={self.active}>"
