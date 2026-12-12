"""SQLAlchemy database engine, session management, and initialization."""

from datetime import datetime, timezone
from typing import Generator, Union
from sqlalchemy import DateTime, create_engine, event, text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, declared_attr, sessionmaker

from app.config import settings


def utcnow() -> datetime:
    """Return a timezone-aware UTC datetime for timestamp defaults."""
    return datetime.now(timezone.utc)


DateTimeUTC = DateTime(timezone=True).with_variant(
    mysql.DATETIME(fsp=6), "mysql"
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    @declared_attr.directive
    def __table_args__(cls):
        return {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        }


def _create_engine(database_url: Union[str, URL]):
    url = make_url(database_url)
    backend = url.get_backend_name()

    if backend == "sqlite":
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            echo=settings.DB_ECHO,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return eng

    if backend == "mysql":
        if "charset" not in url.query:
            url = url.update_query_dict({"charset": "utf8mb4"})
        eng = create_engine(
            url,
            connect_args={"charset": "utf8mb4"},
            pool_pre_ping=True,
            pool_recycle=settings.DB_POOL_RECYCLE,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            echo=settings.DB_ECHO,
        )

        @event.listens_for(eng, "connect")
        def _set_mysql_session_vars(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("SET time_zone = '+00:00'")
            cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci")
            cursor.close()

        return eng

    return create_engine(url, pool_pre_ping=True, echo=settings.DB_ECHO)


engine = _create_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Import all models and create database tables if they do not exist."""
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    dialect_name = engine.dialect.name
    # Safe schema migration for existing databases missing newer optional columns
    if dialect_name == "sqlite":
        with engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(incidents)")).fetchall()
            }
            if cols and "bounding_box" not in cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN bounding_box VARCHAR(128)"))
    elif dialect_name == "mysql":
        with engine.begin() as conn:
            exists = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = 'incidents' "
                    "AND COLUMN_NAME = 'bounding_box'"
                )
            ).scalar()
            if not exists:
                conn.execute(
                    text("ALTER TABLE incidents ADD COLUMN bounding_box VARCHAR(128) NULL")
                )
