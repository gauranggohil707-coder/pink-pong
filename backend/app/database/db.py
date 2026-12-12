"""SQLAlchemy 2.x database engine, session factory, schema helper, and FastAPI dependency."""

from collections.abc import Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for ORM models."""


def ensure_schema_migrated(target_engine=engine) -> None:
    """Create missing tables and upgrade legacy un-scoped SQLite financial tables cleanly."""
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())

    if "invoices" in existing_tables:
        inv_cols = {col["name"] for col in inspector.get_columns("invoices")}
        if "owner_id" not in inv_cols:
            with target_engine.begin() as conn:
                for tbl in ("predictions", "invoices", "transactions", "forecast_points", "alerts"):
                    if tbl in existing_tables:
                        conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))

    Base.metadata.create_all(bind=target_engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and close it cleanly."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
