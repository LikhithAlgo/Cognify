from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import BACKEND_DIR, IS_VERCEL, VERCEL_TMP_DATA, get_settings

settings = get_settings()


def _resolve_sqlite_url(database_url: str) -> str:
    """Ensure SQLite parent directory exists and resolve relative paths (uses /tmp on Vercel)."""
    if database_url.startswith("sqlite:///") and not database_url.endswith(":memory:"):
        raw_path = database_url.replace("sqlite:///", "", 1)
        if IS_VERCEL and raw_path.startswith("./"):
            db_path = (VERCEL_TMP_DATA / "cognify.db").resolve()
        else:
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = (BACKEND_DIR / db_path).resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    return database_url


RESOLVED_DATABASE_URL = _resolve_sqlite_url(settings.DATABASE_URL)

engine = create_engine(
    RESOLVED_DATABASE_URL,
    connect_args={"check_same_thread": False}
    if RESOLVED_DATABASE_URL.startswith("sqlite")
    else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base class for SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Verify SQLite directory creation, test connectivity, and create registered tables."""
    # Import models so SQLAlchemy registers their metadata before create_all
    import app.models  # noqa: F401

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    Base.metadata.create_all(bind=engine)
