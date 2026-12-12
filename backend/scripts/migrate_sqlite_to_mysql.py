"""Safe SQLite-to-MySQL 8.4 data migration and parity verification script.

Usage (from E:\\Urban-Threat-Detection\\backend):
    python scripts\\migrate_sqlite_to_mysql.py
    python scripts\\migrate_sqlite_to_mysql.py --verify-only

Rules enforced by this script:
- Opens the source SQLite database strictly in read-only mode (?mode=ro).
- Never modifies or deletes the source SQLite database.
- Never truncates or deletes existing MySQL records.
- Aborts safely if any target MySQL table already contains rows.
- Wraps all row insertions in a single transaction that rolls back on error.
- Never prints passwords, secrets, or credentialed connection strings.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Sequence, Tuple

from sqlalchemy import Boolean, DateTime, text

# Ensure backend root is on sys.path regardless of how the script is invoked
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.config import settings
from app.database import Base, engine, init_db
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


def _open_sqlite_readonly(sqlite_path: Path) -> sqlite3.Connection:
    if not sqlite_path.exists() or not sqlite_path.is_file():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")
    resolved = sqlite_path.resolve().as_posix()
    return sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)


def _parse_sqlite_datetime(value: Any) -> Any:
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, str):
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt
    return value


def _normalize_row_for_mysql(
    table_name: str, row_dict: Dict[str, Any]
) -> Dict[str, Any]:
    table = Base.metadata.tables[table_name]
    normalized: Dict[str, Any] = {}
    for col in table.columns:
        val = row_dict.get(col.name)
        if val is None:
            normalized[col.name] = None
        elif isinstance(col.type, DateTime):
            normalized[col.name] = _parse_sqlite_datetime(val)
        elif isinstance(col.type, Boolean):
            normalized[col.name] = bool(val)
        else:
            normalized[col.name] = val
    return normalized


def _normalize_comparable_value(col_type: Any, val: Any) -> Any:
    if val is None:
        return None
    if isinstance(col_type, DateTime):
        dt = _parse_sqlite_datetime(val)
        if isinstance(dt, datetime):
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt.isoformat(timespec="microseconds")
        return str(val)
    if isinstance(col_type, Boolean):
        return bool(val)
    if isinstance(val, float):
        return round(val, 6)
    return val


def _fetch_sqlite_rows(
    sqlite_conn: sqlite3.Connection, table_name: str
) -> List[Dict[str, Any]]:
    sqlite_conn.row_factory = sqlite3.Row
    cur = sqlite_conn.cursor()
    rows = cur.execute(f'SELECT * FROM "{table_name}" ORDER BY id ASC').fetchall()
    return [dict(r) for r in rows]


def _get_mysql_row_counts() -> Dict[str, int]:
    counts: Dict[str, int] = {}
    with engine.connect() as conn:
        for table_name in TABLE_MIGRATION_ORDER:
            cnt = conn.execute(text(f"SELECT COUNT(*) FROM `{table_name}`")).scalar()
            counts[table_name] = int(cnt or 0)
    return counts


def _verify_foreign_keys() -> List[str]:
    checks: Sequence[Tuple[str, str]] = (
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

    orphans: List[str] = []
    with engine.connect() as conn:
        for label, sql in checks:
            cnt = int(conn.execute(text(sql)).scalar() or 0)
            if cnt > 0:
                orphans.append(f"{label}: {cnt} orphan row(s)")
    return orphans


def verify_parity(sqlite_path: Path) -> bool:
    """Compare SQLite and MySQL row counts, primary keys, column values, FKs, and AUTO_INCREMENT."""
    sqlite_conn = _open_sqlite_readonly(sqlite_path)
    all_ok = True
    try:
        print("=== Data Parity & Integrity Verification ===")
        for table_name in TABLE_MIGRATION_ORDER:
            table = Base.metadata.tables[table_name]
            src_rows = _fetch_sqlite_rows(sqlite_conn, table_name)
            with engine.connect() as conn:
                dst_result = conn.execute(
                    table.select().order_by(table.c.id.asc())
                ).mappings()
                dst_rows = [dict(r) for r in dst_result]

                auto_inc = conn.execute(
                    text(
                        "SELECT AUTO_INCREMENT FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :tbl"
                    ),
                    {"tbl": table_name},
                ).scalar()

            src_ids = [r["id"] for r in src_rows]
            dst_ids = [r["id"] for r in dst_rows]
            max_id = max(src_ids, default=0)

            mismatches = 0
            if len(src_rows) == len(dst_rows) and src_ids == dst_ids:
                for s_row, d_row in zip(src_rows, dst_rows):
                    for col in table.columns:
                        s_val = _normalize_comparable_value(col.type, s_row.get(col.name))
                        d_val = _normalize_comparable_value(col.type, d_row.get(col.name))
                        if s_val != d_val:
                            mismatches += 1
            else:
                mismatches = -1

            auto_inc_ok = auto_inc is not None and int(auto_inc) >= (max_id + 1)
            row_ok = len(src_rows) == len(dst_rows) and src_ids == dst_ids and mismatches == 0
            status_label = "PASS" if (row_ok and auto_inc_ok) else "FAIL"
            if not (row_ok and auto_inc_ok):
                all_ok = False

            print(
                f"  [{status_label}] {table_name}: sqlite_rows={len(src_rows)}, "
                f"mysql_rows={len(dst_rows)}, ids_match={src_ids == dst_ids}, "
                f"field_mismatches={mismatches}, auto_increment={auto_inc} (min_expected={max_id + 1})"
            )

        orphans = _verify_foreign_keys()
        if orphans:
            all_ok = False
            print("  [FAIL] Foreign key orphans detected:", "; ".join(orphans))
        else:
            print("  [PASS] Foreign key integrity verified across all 11 FK relationships (0 orphans).")
    finally:
        sqlite_conn.close()

    return all_ok


def migrate(sqlite_path: Path, verify_only: bool = False) -> int:
    if not settings.is_mysql:
        print(
            f"ERROR: Target database is not MySQL (current target: {settings.safe_database_url}). "
            "Configure MySQL credentials in backend/.env first.",
            file=sys.stderr,
        )
        return 1

    print(f"Source SQLite (read-only): {sqlite_path}")
    print(f"Target MySQL             : {settings.safe_database_url}")

    # Verify MySQL connectivity and ensure tables exist
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    init_db()

    if verify_only:
        return 0 if verify_parity(sqlite_path) else 1

    existing_counts = _get_mysql_row_counts()
    non_empty = {tbl: cnt for tbl, cnt in existing_counts.items() if cnt > 0}
    if non_empty:
        print(
            "ABORTED: Target MySQL database already contains records in table(s): "
            f"{non_empty}. Refusing to overwrite, truncate, or delete existing data.",
            file=sys.stderr,
        )
        return 2

    sqlite_conn = _open_sqlite_readonly(sqlite_path)
    try:
        staged: Dict[str, List[Dict[str, Any]]] = {}
        for table_name in TABLE_MIGRATION_ORDER:
            raw_rows = _fetch_sqlite_rows(sqlite_conn, table_name)
            staged[table_name] = [_normalize_row_for_mysql(table_name, r) for r in raw_rows]
    finally:
        sqlite_conn.close()

    # Single atomic MySQL transaction for all table inserts
    try:
        with engine.begin() as conn:
            for table_name in TABLE_MIGRATION_ORDER:
                rows = staged[table_name]
                if not rows:
                    continue
                table = Base.metadata.tables[table_name]
                conn.execute(table.insert(), rows)
                print(f"  Inserted {len(rows)} row(s) into `{table_name}`.")
    except Exception as exc:
        print(
            f"ERROR: Migration failed and transaction was rolled back: {exc}",
            file=sys.stderr,
        )
        return 1

    # Synchronize AUTO_INCREMENT after transaction commit (ALTER TABLE causes implicit commit in MySQL)
    with engine.begin() as conn:
        for table_name in TABLE_MIGRATION_ORDER:
            rows = staged[table_name]
            next_id = (max((r["id"] for r in rows), default=0)) + 1
            conn.execute(text(f"ALTER TABLE `{table_name}` AUTO_INCREMENT = {int(next_id)}"))

    print("Migration committed and AUTO_INCREMENT counters synchronized.")
    parity_ok = verify_parity(sqlite_path)
    return 0 if parity_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely migrate UrbanGuard AI data from SQLite to MySQL 8.4."
    )
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=settings.SQLITE_DB_PATH,
        help="Path to source SQLite database (opened read-only).",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only run parity and foreign-key verification without inserting data.",
    )
    args = parser.parse_args()
    return migrate(sqlite_path=args.sqlite_path, verify_only=args.verify_only)


if __name__ == "__main__":
    raise SystemExit(main())
