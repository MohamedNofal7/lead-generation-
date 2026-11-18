from contextlib import contextmanager
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from loguru import logger

from config.settings import settings
from database.models import Base


def _configure_sqlite(dbapi_connection, connection_record):
    dbapi_connection.execute("PRAGMA journal_mode=WAL")
    dbapi_connection.execute("PRAGMA foreign_keys=ON")
    dbapi_connection.execute("PRAGMA synchronous=NORMAL")


def create_db_engine():
    import os
    _turso_url = os.environ.get("TURSO_DATABASE_URL")
    _turso_token = os.environ.get("TURSO_AUTH_TOKEN")
    if _turso_url and _turso_token:
        _host = _turso_url.replace("libsql://", "").replace("https://", "")
        return create_engine(
            f"sqlite+libsql://{_host}?secure=true",
            connect_args={"auth_token": _turso_token},
        )
    url = settings.database_url
    if url.startswith("sqlite"):
        db_path = url.replace("sqlite:///", "")
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, connect_args={"check_same_thread": False})
        event.listen(engine, "connect", _configure_sqlite)
    else:
        engine = create_engine(url, pool_size=10, max_overflow=20, pool_pre_ping=True)
    return engine


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created/verified.")
    migrate_signal_columns()


def migrate_signal_columns():
    """Add signal engine columns to existing DBs that predate the signals system."""
    new_signal_cols = [
        ("playbook_key",     "VARCHAR(100)"),
        ("signal_category",  "VARCHAR(50)"),
        ("detected_value",   "VARCHAR(512)"),
        ("expires_at",       "DATETIME"),
        ("decayed_score",    "FLOAT"),
    ]
    new_lead_cols = [
        ("urgency_tier",         "VARCHAR(20)"),
        ("primary_playbook_key", "VARCHAR(100)"),
        ("signal_stack_score",   "FLOAT"),
    ]
    with engine.connect() as conn:
        existing_signal_cols = {
            row[1] for row in conn.execute(
                __import__("sqlalchemy").text("PRAGMA table_info(signals)")
            )
        }
        for col_name, col_type in new_signal_cols:
            if col_name not in existing_signal_cols:
                conn.execute(__import__("sqlalchemy").text(
                    f"ALTER TABLE signals ADD COLUMN {col_name} {col_type}"
                ))
                logger.info(f"[migrate] Added signals.{col_name}")

        existing_lead_cols = {
            row[1] for row in conn.execute(
                __import__("sqlalchemy").text("PRAGMA table_info(leads)")
            )
        }
        for col_name, col_type in new_lead_cols:
            if col_name not in existing_lead_cols:
                conn.execute(__import__("sqlalchemy").text(
                    f"ALTER TABLE leads ADD COLUMN {col_name} {col_type}"
                ))
                logger.info(f"[migrate] Added leads.{col_name}")


@contextmanager
def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_session() -> Session:
    """For use in Flask app context via dependency injection."""
    return SessionLocal()
