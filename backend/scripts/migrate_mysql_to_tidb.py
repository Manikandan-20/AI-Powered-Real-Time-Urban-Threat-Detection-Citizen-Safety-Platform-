"""Safe local MySQL 8.4 to TiDB Cloud data migration and parity verification script.

Usage (from E:\\Urban-Threat-Detection\\backend):
    python scripts\\migrate_mysql_to_tidb.py --dry-run
    python scripts\\migrate_mysql_to_tidb.py
    python scripts\\migrate_mysql_to_tidb.py --verify-only
    python scripts\\migrate_mysql_to_tidb.py --reset-auto-inc-cache

Environment variables (read at runtime; never hardcode credentials):
    Source (local MySQL - defaults to backend/.env DB_* / DATABASE_URL if SOURCE_* unset):
        SOURCE_DATABASE_URL (optional full URL)
        SOURCE_DB_HOST, SOURCE_DB_PORT, SOURCE_DB_NAME, SOURCE_DB_USER, SOURCE_DB_PASSWORD
        SOURCE_DB_SSL_ENABLED, SOURCE_DB_SSL_CA (optional)

    Target (TiDB Cloud - required at runtime; TLS verification is always enforced):
        TIDB_DATABASE_URL (optional full URL)
        TIDB_HOST, TIDB_PORT (default 4000), TIDB_NAME (default urban_threat_detection),
        TIDB_USER, TIDB_PASSWORD, TIDB_SSL_CA (optional; defaults to certifi CA bundle)

Safety guarantees:
- Opens source local MySQL in read-only session mode (SET SESSION TRANSACTION READ ONLY).
- Never modifies, truncates, or deletes local MySQL records or tables.
- Enforces TLS certificate and hostname verification on TiDB Cloud connections.
- Dry-run mode performs all preflight and validation checks without creating tables or inserting rows.
- Verify-only mode is strictly read-only and uses SHOW TABLE ... NEXT_ROW_ID on TiDB (information_schema.TABLES on ordinary MySQL).
- Reset-auto-inc-cache mode is an explicit standalone operation (ALTER TABLE ... AUTO_INCREMENT = 0) that clears TiDB distributed AUTO_ID_CACHE without inserting, deleting, or re-migrating rows.
- Aborts safely if any target TiDB table already contains rows.
- Wraps all row insertions in a single transaction that rolls back on error.
- Never prints passwords, secrets, or credentialed connection strings.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import Boolean, DateTime, inspect, text
from sqlalchemy.engine import Engine, URL, make_url

# Ensure backend root is on sys.path regardless of how the script is invoked
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.config import settings
from app.database import Base, create_configured_engine, init_db
import app.models  # noqa: F401


# Strict parent-before-child foreign-key dependency order
TABLE_MIGRATION_ORDER: Sequence[str] = (
    "users",
    "cameras",
    "video_jobs",
    "incidents",
    "emergency_reports",
    "alerts",
)

FK_INTEGRITY_CHECKS: Sequence[Tuple[str, str]] = (
    (
        "cameras.created_by -> users.id",
        "SELECT COUNT(*) FROM cameras c LEFT JOIN users u ON c.created_by = u.id "
        "WHERE c.created_by IS NOT NULL AND u.id IS NULL",
    ),
    (
        "video_jobs.camera_id -> cameras.id",
        "SELECT COUNT(*) FROM video_jobs v LEFT JOIN cameras c ON v.camera_id = c.id "
        "WHERE v.camera_id IS NOT NULL AND c.id IS NULL",
    ),
    (
        "video_jobs.uploaded_by -> users.id",
        "SELECT COUNT(*) FROM video_jobs v LEFT JOIN users u ON v.uploaded_by = u.id "
        "WHERE v.uploaded_by IS NOT NULL AND u.id IS NULL",
    ),
    (
        "incidents.camera_id -> cameras.id",
        "SELECT COUNT(*) FROM incidents i LEFT JOIN cameras c ON i.camera_id = c.id "
        "WHERE i.camera_id IS NOT NULL AND c.id IS NULL",
    ),
    (
        "incidents.video_job_id -> video_jobs.id",
        "SELECT COUNT(*) FROM incidents i LEFT JOIN video_jobs v ON i.video_job_id = v.id "
        "WHERE i.video_job_id IS NOT NULL AND v.id IS NULL",
    ),
    (
        "incidents.reported_by -> users.id",
        "SELECT COUNT(*) FROM incidents i LEFT JOIN users u ON i.reported_by = u.id "
        "WHERE i.reported_by IS NOT NULL AND u.id IS NULL",
    ),
    (
        "emergency_reports.user_id -> users.id",
        "SELECT COUNT(*) FROM emergency_reports e LEFT JOIN users u ON e.user_id = u.id "
        "WHERE u.id IS NULL",
    ),
    (
        "emergency_reports.incident_id -> incidents.id",
        "SELECT COUNT(*) FROM emergency_reports e LEFT JOIN incidents i ON e.incident_id = i.id "
        "WHERE e.incident_id IS NOT NULL AND i.id IS NULL",
    ),
    (
        "alerts.incident_id -> incidents.id",
        "SELECT COUNT(*) FROM alerts a LEFT JOIN incidents i ON a.incident_id = i.id "
        "WHERE a.incident_id IS NOT NULL AND i.id IS NULL",
    ),
    (
        "alerts.emergency_report_id -> emergency_reports.id",
        "SELECT COUNT(*) FROM alerts a LEFT JOIN emergency_reports e ON a.emergency_report_id = e.id "
        "WHERE a.emergency_report_id IS NOT NULL AND e.id IS NULL",
    ),
    (
        "alerts.camera_id -> cameras.id",
        "SELECT COUNT(*) FROM alerts a LEFT JOIN cameras c ON a.camera_id = c.id "
        "WHERE a.camera_id IS NOT NULL AND c.id IS NULL",
    ),
)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _build_source_mysql_config() -> Tuple[URL, bool, Optional[str]]:
    """Resolve local MySQL source URL from SOURCE_* env vars or active settings."""
    source_url_raw = (os.environ.get("SOURCE_DATABASE_URL") or "").strip()
    if source_url_raw:
        url = make_url(source_url_raw)
        if url.get_backend_name() != "mysql":
            raise ValueError(
                f"SOURCE_DATABASE_URL must use a mysql backend (got '{url.get_backend_name()}')."
            )
        ssl_enabled = _env_bool("SOURCE_DB_SSL_ENABLED", False) or ("ssl_ca" in url.query)
        ssl_ca = os.environ.get("SOURCE_DB_SSL_CA")
        return url, ssl_enabled, ssl_ca

    if os.environ.get("SOURCE_DB_HOST") or os.environ.get("SOURCE_DB_PASSWORD"):
        host = (os.environ.get("SOURCE_DB_HOST") or "localhost").strip()
        port = int(os.environ.get("SOURCE_DB_PORT") or 3306)
        database = (os.environ.get("SOURCE_DB_NAME") or "urban_threat_detection").strip()
        user = (os.environ.get("SOURCE_DB_USER") or "").strip()
        password = os.environ.get("SOURCE_DB_PASSWORD")
        if not user or not password:
            raise ValueError(
                "SOURCE_DB_USER and SOURCE_DB_PASSWORD are required when overriding SOURCE_DB_*."
            )
        url = URL.create(
            drivername="mysql+pymysql",
            username=user,
            password=password,
            host=host,
            port=port,
            database=database,
            query={"charset": "utf8mb4"},
        )
        ssl_enabled = _env_bool("SOURCE_DB_SSL_ENABLED", False)
        ssl_ca = os.environ.get("SOURCE_DB_SSL_CA")
        return url, ssl_enabled, ssl_ca

    if not settings.is_mysql:
        raise ValueError(
            "Active backend/.env target is not MySQL "
            f"(resolved: {settings.safe_database_url}). "
            "Configure local MySQL in backend/.env or set SOURCE_DATABASE_URL / SOURCE_DB_*."
        )
    return settings.sqlalchemy_database_url, settings.requires_mysql_tls, settings.DB_SSL_CA


def _build_target_tidb_config() -> Tuple[URL, Optional[str]]:
    """Resolve TiDB Cloud target URL strictly from TIDB_* runtime environment variables."""
    tidb_url_raw = (os.environ.get("TIDB_DATABASE_URL") or "").strip()
    ssl_ca = (os.environ.get("TIDB_SSL_CA") or "").strip() or None

    if tidb_url_raw:
        url = make_url(tidb_url_raw)
        if url.get_backend_name() != "mysql":
            raise ValueError(
                f"TIDB_DATABASE_URL must use a mysql/mysql+pymysql URL (got '{url.get_backend_name()}')."
            )
        if not url.host or not url.username or not url.password or not url.database:
            raise ValueError(
                "TIDB_DATABASE_URL must include host, username, password, and database name."
            )
        return url, ssl_ca

    host = (os.environ.get("TIDB_HOST") or "").strip()
    port = int(os.environ.get("TIDB_PORT") or 4000)
    database = (os.environ.get("TIDB_NAME") or "urban_threat_detection").strip()
    user = (os.environ.get("TIDB_USER") or "").strip()
    password = os.environ.get("TIDB_PASSWORD")

    missing = [
        name
        for name, val in (
            ("TIDB_HOST", host),
            ("TIDB_USER", user),
            ("TIDB_PASSWORD", password),
        )
        if not val
    ]
    if missing:
        raise ValueError(
            "Missing required TiDB Cloud environment variable(s): "
            f"{', '.join(missing)}. Set TIDB_* (or TIDB_DATABASE_URL) before running."
        )

    url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
        query={"charset": "utf8mb4"},
    )
    return url, ssl_ca


def _normalize_datetime_utc(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        value = datetime.fromisoformat(raw)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    return value


def _normalize_row_for_insert(table_name: str, row_dict: Dict[str, Any]) -> Dict[str, Any]:
    table = Base.metadata.tables[table_name]
    normalized: Dict[str, Any] = {}
    for col in table.columns:
        val = row_dict.get(col.name)
        if val is None:
            normalized[col.name] = None
        elif isinstance(col.type, DateTime):
            normalized[col.name] = _normalize_datetime_utc(val)
        elif isinstance(col.type, Boolean):
            normalized[col.name] = bool(val)
        else:
            normalized[col.name] = val
    return normalized


def _normalize_comparable(col_type: Any, val: Any) -> Any:
    if val is None:
        return None
    if isinstance(col_type, DateTime):
        dt = _normalize_datetime_utc(val)
        if isinstance(dt, datetime):
            return dt.replace(tzinfo=None).isoformat(timespec="microseconds")
        return str(val)
    if isinstance(col_type, Boolean):
        return bool(val)
    if isinstance(val, float):
        return float(val)
    return val


def _values_equal(col_type: Any, a: Any, b: Any) -> bool:
    norm_a = _normalize_comparable(col_type, a)
    norm_b = _normalize_comparable(col_type, b)
    if isinstance(norm_a, float) and isinstance(norm_b, float):
        return math.isclose(norm_a, norm_b, rel_tol=1e-9, abs_tol=1e-9)
    return norm_a == norm_b


def _fetch_table_rows(eng: Engine, table_name: str) -> List[Dict[str, Any]]:
    table = Base.metadata.tables[table_name]
    with eng.connect() as conn:
        result = conn.execute(table.select().order_by(table.c.id.asc())).mappings()
        return [dict(r) for r in result]


def _get_existing_tables(eng: Engine) -> set[str]:
    return set(inspect(eng).get_table_names())


def _get_row_counts(eng: Engine, table_names: Sequence[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    with eng.connect() as conn:
        for table_name in table_names:
            cnt = conn.execute(text(f"SELECT COUNT(*) FROM `{table_name}`")).scalar()
            counts[table_name] = int(cnt or 0)
    return counts


def _verify_foreign_keys(eng: Engine) -> List[str]:
    orphans: List[str] = []
    with eng.connect() as conn:
        for label, sql in FK_INTEGRITY_CHECKS:
            cnt = int(conn.execute(text(sql)).scalar() or 0)
            if cnt > 0:
                orphans.append(f"{label}: {cnt} orphan row(s)")
    return orphans


def _get_ssl_cipher(eng: Engine) -> Optional[str]:
    with eng.connect() as conn:
        row = conn.execute(text("SHOW STATUS LIKE 'Ssl_cipher'")).fetchone()
        if row and len(row) >= 2 and row[1]:
            return str(row[1])
    return None


def _is_tidb_target(eng: Engine) -> bool:
    """Return True when the target database reports TiDB in SELECT VERSION()."""
    with eng.connect() as conn:
        version = conn.execute(text("SELECT VERSION()")).scalar()
    return "tidb" in str(version or "").lower()


def _parse_tidb_create_table_flags(create_table_sql: Optional[str]) -> Dict[str, bool]:
    """Inspect TiDB SHOW CREATE TABLE DDL for NONCLUSTERED, AUTO_ID_CACHE=1, or AUTO_RANDOM."""
    ddl = create_table_sql or ""
    return {
        "is_nonclustered": bool(re.search(r"\bNONCLUSTERED\b", ddl, re.IGNORECASE)),
        "auto_id_cache_1": bool(re.search(r"\bAUTO_ID_CACHE\s*=?\s*1\b", ddl, re.IGNORECASE)),
        "auto_random": bool(re.search(r"\bAUTO_RANDOM\b", ddl, re.IGNORECASE)),
    }


def _read_next_global_row_id(row: Dict[str, Any]) -> Optional[int]:
    raw = row.get("NEXT_GLOBAL_ROW_ID")
    if raw is None:
        raw = row.get("NEXT_ROW_ID")
    return int(raw) if raw is not None else None


def _extract_tidb_next_auto_inc(
    rows: Sequence[Dict[str, Any]],
    pk_column: str = "id",
    create_table_sql: Optional[str] = None,
) -> Optional[int]:
    """Select the active id allocator row from TiDB SHOW TABLE ... NEXT_ROW_ID output.

    In TiDB v8.5.3 with a clustered integer primary key (PKIsHandle) and default
    AUTO_ID_CACHE = 0, `id` allocation is backed by `_TIDB_ROWID` (RowIDAllocType)
    while the separate `AUTO_INCREMENT` entry stays unused at 1. When the primary
    key is NONCLUSTERED or `AUTO_ID_CACHE = 1` is configured, the active allocator
    for `id` is `AUTO_INCREMENT`.
    """
    normalized_rows = [
        {str(k).upper(): v for k, v in row.items()}
        for row in rows
    ]
    pk_lower = pk_column.lower()
    pk_rows = [
        row
        for row in normalized_rows
        if str(row.get("COLUMN_NAME") or "").strip().lower() == pk_lower
    ]

    flags = _parse_tidb_create_table_flags(create_table_sql)

    def _find_by_types(candidates: Sequence[Dict[str, Any]], types: set[str]) -> Optional[int]:
        for row in candidates:
            id_type = str(row.get("ID_TYPE") or "").strip().upper()
            if id_type in types:
                return _read_next_global_row_id(row)
        return None

    if flags["auto_random"]:
        val = _find_by_types(pk_rows, {"AUTO_RANDOM"})
        if val is not None:
            return val

    if flags["is_nonclustered"] or flags["auto_id_cache_1"]:
        val = _find_by_types(pk_rows, {"AUTO_INCREMENT", "AUTOINC"})
        if val is not None:
            return val
        return _find_by_types(normalized_rows, {"AUTO_INCREMENT", "AUTOINC"})

    # Default clustered PK with AUTO_ID_CACHE = 0: TiDB uses _TIDB_ROWID on `pk_column`.
    val = _find_by_types(pk_rows, {"_TIDB_ROWID", "ROWID"})
    if val is not None:
        return val

    # Fallback if a table/config exposes only AUTO_INCREMENT on `pk_column`
    val = _find_by_types(pk_rows, {"AUTO_INCREMENT", "AUTOINC"})
    if val is not None:
        return val

    return _find_by_types(normalized_rows, {"AUTO_INCREMENT", "AUTOINC"})


def _fetch_next_auto_increment(
    eng: Engine, table_name: str, *, is_tidb: bool
) -> Tuple[Optional[int], str]:
    """Read next auto-increment value using TiDB NEXT_ROW_ID or MySQL information_schema."""
    if table_name not in TABLE_MIGRATION_ORDER:
        raise ValueError(f"Unsupported table name for metadata inspection: {table_name}")

    with eng.connect() as conn:
        if is_tidb:
            create_row = conn.execute(text(f"SHOW CREATE TABLE `{table_name}`")).fetchone()
            create_ddl = (
                str(create_row[1])
                if create_row and len(create_row) >= 2 and create_row[1] is not None
                else None
            )
            rows = [
                dict(r)
                for r in conn.execute(
                    text(f"SHOW TABLE `{table_name}` NEXT_ROW_ID")
                ).mappings()
            ]
            return (
                _extract_tidb_next_auto_inc(rows, create_table_sql=create_ddl),
                "next_global_row_id",
            )

        auto_inc = conn.execute(
            text(
                "SELECT AUTO_INCREMENT FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :tbl"
            ),
            {"tbl": table_name},
        ).scalar()
        return (int(auto_inc) if auto_inc is not None else None), "auto_increment"


def _reset_tidb_auto_inc_cache(target_engine: Engine) -> bool:
    """Explicitly clear TiDB distributed AUTO_ID_CACHE for all 6 tables without touching rows."""
    if not _is_tidb_target(target_engine):
        print(
            "ERROR: --reset-auto-inc-cache is only supported against TiDB targets.",
            file=sys.stderr,
        )
        return False

    tgt_tables = _get_existing_tables(target_engine)
    missing_tgt = [t for t in TABLE_MIGRATION_ORDER if t not in tgt_tables]
    if missing_tgt:
        print(
            f"ERROR: Target TiDB is missing table(s): {missing_tgt}. Refusing to proceed.",
            file=sys.stderr,
        )
        return False

    print("=== Resetting TiDB AUTO_INCREMENT Allocator Cache ===")
    with target_engine.begin() as conn:
        for table_name in TABLE_MIGRATION_ORDER:
            # TiDB clears unallocated cross-node AUTO_ID_CACHE batches on AUTO_INCREMENT = 0
            # and realigns the allocator safely relative to existing MAX(id) values.
            conn.execute(text(f"ALTER TABLE `{table_name}` AUTO_INCREMENT = 0"))
            print(f"  Cleared AUTO_ID_CACHE on `{table_name}` (ALTER TABLE ... AUTO_INCREMENT = 0).")

    return True


def _run_preflight(
    source_engine: Engine, target_engine: Engine
) -> Tuple[bool, Dict[str, int], set[str]]:
    """Verify connectivity, TLS on TiDB, source schema & FKs, and target status."""
    print("=== Preflight Checks ===")
    with source_engine.connect() as conn:
        src_ver = conn.execute(text("SELECT VERSION()")).scalar()
        src_db = conn.execute(text("SELECT DATABASE()")).scalar()
    print(f"  [PASS] Source MySQL connected (version={src_ver}, db={src_db}, read_only=ON).")

    with target_engine.connect() as conn:
        tgt_ver = conn.execute(text("SELECT VERSION()")).scalar()
        tgt_db = conn.execute(text("SELECT DATABASE()")).scalar()
    ssl_cipher = _get_ssl_cipher(target_engine)
    if not ssl_cipher:
        print(
            "  [FAIL] Target TiDB connection does not report an active TLS cipher.",
            file=sys.stderr,
        )
        return False, {}, set()

    print(
        f"  [PASS] Target TiDB connected over verified TLS "
        f"(version={tgt_ver}, db={tgt_db}, cipher={ssl_cipher})."
    )
    if "tidb" not in str(tgt_ver).lower():
        print(
            f"  [WARN] Target VERSION() '{tgt_ver}' does not contain 'TiDB'. Verify target host.",
        )

    src_tables = _get_existing_tables(source_engine)
    missing_src = [t for t in TABLE_MIGRATION_ORDER if t not in src_tables]
    if missing_src:
        print(
            f"  [FAIL] Source MySQL is missing required table(s): {missing_src}",
            file=sys.stderr,
        )
        return False, {}, set()

    src_counts = _get_row_counts(source_engine, TABLE_MIGRATION_ORDER)
    print(f"  [PASS] Source row counts: {src_counts}")

    src_orphans = _verify_foreign_keys(source_engine)
    if src_orphans:
        print(
            f"  [FAIL] Source MySQL has foreign-key integrity errors: {'; '.join(src_orphans)}",
            file=sys.stderr,
        )
        return False, src_counts, set()
    print("  [PASS] Source foreign-key integrity verified (0 orphans across 11 relationships).")

    tgt_tables = _get_existing_tables(target_engine)
    return True, src_counts, tgt_tables


def verify_parity(source_engine: Engine, target_engine: Engine) -> bool:
    """Compare source MySQL and target TiDB row counts, PKs, field values, FKs, and AUTO_INCREMENT."""
    all_ok = True
    print("=== Data Parity & Integrity Verification ===")

    tgt_tables = _get_existing_tables(target_engine)
    missing_tgt = [t for t in TABLE_MIGRATION_ORDER if t not in tgt_tables]
    if missing_tgt:
        print(f"  [FAIL] Target TiDB missing table(s): {missing_tgt}", file=sys.stderr)
        return False

    is_tidb = _is_tidb_target(target_engine)

    for table_name in TABLE_MIGRATION_ORDER:
        table = Base.metadata.tables[table_name]
        src_rows = _fetch_table_rows(source_engine, table_name)
        dst_rows = _fetch_table_rows(target_engine, table_name)

        auto_inc, metric_label = _fetch_next_auto_increment(
            target_engine, table_name, is_tidb=is_tidb
        )

        src_ids = [r["id"] for r in src_rows]
        dst_ids = [r["id"] for r in dst_rows]
        max_id = max(dst_ids, default=0)

        mismatches = 0
        if len(src_rows) == len(dst_rows) and src_ids == dst_ids:
            for s_row, d_row in zip(src_rows, dst_rows):
                for col in table.columns:
                    if not _values_equal(col.type, s_row.get(col.name), d_row.get(col.name)):
                        mismatches += 1
        else:
            mismatches = -1

        if is_tidb:
            # TiDB NEXT_GLOBAL_ROW_ID must be >= 1 for empty tables and >= max_id + 1 otherwise.
            auto_inc_ok = auto_inc is not None and int(auto_inc) >= (max_id + 1)
        elif max_id == 0:
            auto_inc_ok = auto_inc is None or int(auto_inc) >= 1
        else:
            auto_inc_ok = auto_inc is not None and int(auto_inc) >= (max_id + 1)

        row_ok = len(src_rows) == len(dst_rows) and src_ids == dst_ids and mismatches == 0
        status_label = "PASS" if (row_ok and auto_inc_ok) else "FAIL"
        if not (row_ok and auto_inc_ok):
            all_ok = False

        print(
            f"  [{status_label}] {table_name}: mysql_rows={len(src_rows)}, "
            f"tidb_rows={len(dst_rows)}, ids_match={src_ids == dst_ids}, "
            f"field_mismatches={mismatches}, {metric_label}={auto_inc} (min_expected={max_id + 1})"
        )

    orphans = _verify_foreign_keys(target_engine)
    if orphans:
        all_ok = False
        print("  [FAIL] Foreign-key orphans detected in TiDB:", "; ".join(orphans))
    else:
        print("  [PASS] Foreign-key integrity verified across all 11 FK relationships (0 orphans).")

    return all_ok


def run_migration(
    dry_run: bool = False,
    verify_only: bool = False,
    reset_auto_inc_cache: bool = False,
    batch_size: int = 500,
) -> int:
    if batch_size < 1:
        print("ERROR: --batch-size must be >= 1.", file=sys.stderr)
        return 1

    try:
        src_url, src_ssl_enabled, src_ssl_ca = _build_source_mysql_config()
        tgt_url, tgt_ssl_ca = _build_target_tidb_config()
    except Exception as exc:
        print(f"ERROR: Configuration error: {exc}", file=sys.stderr)
        return 1

    if (
        (src_url.host or "").lower(),
        src_url.port or 3306,
        src_url.database,
    ) == (
        (tgt_url.host or "").lower(),
        tgt_url.port or 4000,
        tgt_url.database,
    ):
        print(
            "ERROR: Source and target resolve to the exact same host, port, and database.",
            file=sys.stderr,
        )
        return 1

    print(f"Source MySQL (read-only): {src_url.render_as_string(hide_password=True)}")
    print(f"Target TiDB (TLS)       : {tgt_url.render_as_string(hide_password=True)}")

    source_engine = create_configured_engine(
        src_url,
        ssl_enabled=src_ssl_enabled,
        ssl_ca=src_ssl_ca,
        pool_size=2,
        max_overflow=2,
        pool_recycle=300,
        read_only=True,
    )
    target_engine = create_configured_engine(
        tgt_url,
        ssl_enabled=True,
        ssl_ca=tgt_ssl_ca,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300,
        read_only=False,
    )

    try:
        preflight_ok, src_counts, tgt_tables = _run_preflight(source_engine, target_engine)
        if not preflight_ok:
            return 1

        if verify_only:
            return 0 if verify_parity(source_engine, target_engine) else 1

        if reset_auto_inc_cache:
            if not _reset_tidb_auto_inc_cache(target_engine):
                return 1
            return 0 if verify_parity(source_engine, target_engine) else 1

        # Validate target emptiness for any tables that already exist in TiDB
        existing_tgt_tables = [t for t in TABLE_MIGRATION_ORDER if t in tgt_tables]
        if existing_tgt_tables:
            tgt_counts = _get_row_counts(target_engine, existing_tgt_tables)
            non_empty = {tbl: cnt for tbl, cnt in tgt_counts.items() if cnt > 0}
            if non_empty:
                print(
                    "ABORTED: Target TiDB database already contains records in table(s): "
                    f"{non_empty}. Refusing to overwrite, truncate, or delete existing data.",
                    file=sys.stderr,
                )
                return 2
            print(f"  [PASS] Existing target TiDB table(s) are empty: {tgt_counts}")
        else:
            print("  [INFO] Target TiDB tables do not exist yet (will be created on actual migration).")

        # Stage and normalize source rows in memory (validates types/timestamps without writing)
        staged: Dict[str, List[Dict[str, Any]]] = {}
        for table_name in TABLE_MIGRATION_ORDER:
            raw_rows = _fetch_table_rows(source_engine, table_name)
            staged[table_name] = [_normalize_row_for_insert(table_name, r) for r in raw_rows]

        if dry_run:
            print("=== Dry-Run Summary (No tables created, no records written) ===")
            for table_name in TABLE_MIGRATION_ORDER:
                rows = staged[table_name]
                max_id = max((r["id"] for r in rows), default=0)
                print(
                    f"  [DRY-RUN] {table_name}: ready_rows={len(rows)}, "
                    f"source_count={src_counts.get(table_name, 0)}, max_id={max_id}"
                )
            print("Dry-run completed successfully. Re-run without --dry-run to execute migration.")
            return 0

        # Ensure all 6 tables exist in TiDB Cloud (preserving PKs, FKs, indexes, DATETIME(6), utf8mb4)
        init_db(target_engine=target_engine)

        # Re-check all 6 target tables are empty after init_db
        post_init_counts = _get_row_counts(target_engine, TABLE_MIGRATION_ORDER)
        non_empty_post = {tbl: cnt for tbl, cnt in post_init_counts.items() if cnt > 0}
        if non_empty_post:
            print(
                "ABORTED: Target TiDB database already contains records in table(s): "
                f"{non_empty_post}.",
                file=sys.stderr,
            )
            return 2

        # Single atomic transaction for all inserts across the 6 tables in FK order
        print("=== Executing Migration ===")
        try:
            with target_engine.begin() as conn:
                for table_name in TABLE_MIGRATION_ORDER:
                    rows = staged[table_name]
                    if not rows:
                        print(f"  Skipped `{table_name}` (0 rows).")
                        continue
                    table = Base.metadata.tables[table_name]
                    for start in range(0, len(rows), batch_size):
                        conn.execute(table.insert(), rows[start : start + batch_size])
                    print(f"  Inserted {len(rows)} row(s) into `{table_name}`.")
        except Exception as exc:
            print(
                f"ERROR: Migration failed and transaction was rolled back: {exc}",
                file=sys.stderr,
            )
            return 1

        # Synchronize AUTO_INCREMENT for non-empty tables after commit
        with target_engine.begin() as conn:
            for table_name in TABLE_MIGRATION_ORDER:
                rows = staged[table_name]
                max_id = max((r["id"] for r in rows), default=0)
                if max_id > 0:
                    next_id = max_id + 1
                    conn.execute(
                        text(f"ALTER TABLE `{table_name}` AUTO_INCREMENT = {int(next_id)}")
                    )

        print("Migration committed and AUTO_INCREMENT counters synchronized.")
        parity_ok = verify_parity(source_engine, target_engine)
        return 0 if parity_ok else 1
    finally:
        source_engine.dispose()
        target_engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely migrate UrbanGuard AI data from local MySQL 8.4 to TiDB Cloud."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Run preflight, emptiness, and data normalization checks without creating tables or inserting rows.",
    )
    mode_group.add_argument(
        "--verify-only",
        action="store_true",
        help="Run read-only parity, foreign-key, and AUTO_INCREMENT/NEXT_ROW_ID checks without modifying data.",
    )
    mode_group.add_argument(
        "--reset-auto-inc-cache",
        action="store_true",
        help=(
            "Explicitly clear TiDB AUTO_ID_CACHE (ALTER TABLE ... AUTO_INCREMENT = 0) across all "
            "6 tables without migrating or modifying rows, then run read-only parity verification."
        ),
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Number of rows per batched INSERT within the migration transaction (default: 500).",
    )
    args = parser.parse_args()
    return run_migration(
        dry_run=args.dry_run,
        verify_only=args.verify_only,
        reset_auto_inc_cache=args.reset_auto_inc_cache,
        batch_size=args.batch_size,
    )


if __name__ == "__main__":
    raise SystemExit(main())
