"""SQLAlchemy database engine, session management, and initialization."""

from datetime import datetime, timezone
from pathlib import Path
import ssl
from typing import Any, Dict, Generator, Optional, Union
import certifi
from sqlalchemy import DateTime, create_engine, event, text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Engine, URL, make_url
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


_SSL_QUERY_KEYS = (
    "ssl",
    "ssl_ca",
    "ssl_capath",
    "ssl_cert",
    "ssl_key",
    "ssl_cipher",
    "ssl_check_hostname",
    "ssl_disabled",
    "ssl_verify_cert",
    "ssl_verify_identity",
)
_FALSY_VALUES = {"0", "false", "no", "off", "none"}


def build_mysql_ssl_context(ca_path: Optional[str] = None) -> ssl.SSLContext:
    """Create a strict TLS context enforcing CA and hostname verification."""
    resolved_ca: Optional[Path] = None
    if ca_path and ca_path.strip():
        resolved_ca = settings.resolve_ssl_ca_path(ca_path)
        if resolved_ca is None or not resolved_ca.is_file():
            raise FileNotFoundError(f"Configured MySQL/TiDB SSL CA file not found: {ca_path}")
    else:
        resolved_ca = Path(certifi.where())
        if not resolved_ca.is_file():
            raise FileNotFoundError(f"Default certifi CA bundle not found: {resolved_ca}")

    ctx = ssl.create_default_context(cafile=str(resolved_ca))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.check_hostname = True
    return ctx


def _validate_and_strip_ssl_query(url: URL) -> tuple[URL, Optional[str]]:
    """Reject insecure SSL query overrides and return (clean_url, ssl_ca)."""
    q = dict(url.query)
    for key in ("ssl_check_hostname", "ssl_verify_cert", "ssl_verify_identity"):
        if key in q and str(q[key]).strip().lower() in _FALSY_VALUES:
            raise ValueError(f"Disabling TLS verification via '{key}' is not permitted.")
    if "ssl_disabled" in q and str(q["ssl_disabled"]).strip().lower() not in _FALSY_VALUES:
        raise ValueError("Disabling TLS via 'ssl_disabled' is not permitted.")

    raw_ca = q.get("ssl_ca")
    ssl_ca = str(raw_ca) if raw_ca else None
    cleaned_query = {k: v for k, v in q.items() if k not in _SSL_QUERY_KEYS}
    return url.set(query=cleaned_query), ssl_ca


def create_configured_engine(
    database_url: Union[str, URL],
    *,
    ssl_enabled: Optional[bool] = None,
    ssl_ca: Optional[str] = None,
    pool_size: Optional[int] = None,
    max_overflow: Optional[int] = None,
    pool_recycle: Optional[int] = None,
    read_only: bool = False,
) -> Engine:
    """Create a SQLAlchemy engine for SQLite, local MySQL 8.4, or TiDB Cloud with TLS."""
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
        url, query_ssl_ca = _validate_and_strip_ssl_query(url)
        if "charset" not in url.query:
            url = url.update_query_dict({"charset": "utf8mb4"})

        effective_ca = (ssl_ca or "").strip() or query_ssl_ca or None
        host = (url.host or "").strip().lower()
        use_tls = bool(
            ssl_enabled
            or effective_ca
            or host.endswith(".tidbcloud.com")
        )

        connect_args: Dict[str, Any] = {"charset": "utf8mb4"}
        if use_tls:
            connect_args["ssl"] = build_mysql_ssl_context(effective_ca)

        eng = create_engine(
            url,
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_recycle=settings.DB_POOL_RECYCLE if pool_recycle is None else pool_recycle,
            pool_size=settings.DB_POOL_SIZE if pool_size is None else pool_size,
            max_overflow=settings.DB_MAX_OVERFLOW if max_overflow is None else max_overflow,
            echo=settings.DB_ECHO,
        )

        @event.listens_for(eng, "connect")
        def _set_mysql_session_vars(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("SET time_zone = '+00:00'")
            cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci")
            if read_only:
                cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.close()

        return eng

    return create_engine(url, pool_pre_ping=True, echo=settings.DB_ECHO)


def _create_engine(database_url: Union[str, URL]) -> Engine:
    return create_configured_engine(
        database_url,
        ssl_enabled=settings.requires_mysql_tls,
        ssl_ca=settings.DB_SSL_CA,
    )


engine = _create_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(target_engine: Optional[Engine] = None) -> None:
    """Import all models and create database tables if they do not exist."""
    import app.models  # noqa: F401

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)

    dialect_name = active_engine.dialect.name
    # Safe schema migration for existing databases missing newer optional columns
    if dialect_name == "sqlite":
        with active_engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(incidents)")).fetchall()
            }
            if cols and "bounding_box" not in cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN bounding_box VARCHAR(128)"))
    elif dialect_name == "mysql":
        with active_engine.begin() as conn:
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
