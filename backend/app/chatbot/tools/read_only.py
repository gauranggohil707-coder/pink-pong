"""Read-only SQLAlchemy session wrapper for chatbot financial tools."""

from contextlib import contextmanager
from collections.abc import Generator
from sqlalchemy import text
from sqlalchemy.orm import Session


@contextmanager
def read_only_session(db: Session) -> Generator[Session, None, None]:
    """Ensure SQLite rejects any accidental writes while chatbot tools execute."""
    bind = db.get_bind()
    is_sqlite = bind is not None and bind.dialect.name == "sqlite"
    if is_sqlite:
        db.execute(text("PRAGMA query_only = ON"))
    try:
        yield db
    finally:
        if is_sqlite:
            try:
                db.execute(text("PRAGMA query_only = OFF"))
            except Exception:
                pass
