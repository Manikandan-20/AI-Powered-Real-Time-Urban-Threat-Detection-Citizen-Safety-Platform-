"""Mocked unit tests for MySQL-to-TiDB verification and AUTO_ID_CACHE reset logic."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

import pytest
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts import migrate_mysql_to_tidb as mig


def _sample_rows_by_table() -> Dict[str, List[Dict[str, Any]]]:
    ts = datetime(2026, 12, 18, 2, 0, 0, tzinfo=timezone.utc)
    return {
        "users": [
            {
                "id": i,
                "full_name": f"User {i}",
                "email": f"u{i}@example.com",
                "hashed_password": "hash",
                "role": "ADMIN" if i == 1 else "CITIZEN",
                "is_active": True,
                "created_at": ts,
                "updated_at": ts,
            }
            for i in (1, 2, 3)
        ],
        "cameras": [],
        "video_jobs": [
            {
                "id": i,
                "filename": f"v{i}.mp4",
                "original_filename": f"v{i}.mp4",
                "file_path": f"uploads/v{i}.mp4",
                "file_size_bytes": 1024,
                "status": "COMPLETED",
                "camera_id": None,
                "uploaded_by": 1,
                "total_frames": 10,
                "processed_frames": 10,
                "fps": 30.0,
                "duration_seconds": 1.0,
                "max_person_count": 2,
                "avg_person_count": 1.5,
                "crowd_density_level": "LOW",
                "summary_json": "{}",
                "error_message": None,
                "created_at": ts,
                "started_at": ts,
                "completed_at": ts,
            }
            for i in (1, 2)
        ],
        "incidents": [
            {
                "id": i,
                "incident_type": "FIRE",
                "severity": "HIGH",
                "confidence_score": 0.9,
                "camera_id": None,
                "video_job_id": 1,
                "timestamp": ts,
                "description": f"Incident {i}",
                "evidence_path": None,
                "bounding_box": None,
                "status": "OPEN",
                "reported_by": 1,
                "created_at": ts,
                "updated_at": ts,
            }
            for i in range(1, 7)
        ],
        "emergency_reports": [
            {
                "id": i,
                "user_id": 2,
                "is_sos": False,
                "category": "Other",
                "description": f"Report {i}",
                "location_consent": False,
                "latitude": None,
                "longitude": None,
                "manual_address": None,
                "status": "PENDING",
                "incident_id": None,
                "created_at": ts,
                "updated_at": ts,
            }
            for i in range(1, 6)
        ],
        "alerts": [
            {
                "id": i,
                "incident_id": 1,
                "emergency_report_id": None,
                "camera_id": None,
                "alert_type": "FIRE",
                "severity": "HIGH",
                "message": f"Alert {i}",
                "timestamp": ts,
                "is_read": False,
                "created_at": ts,
            }
            for i in range(1, 6)
        ],
    }


class _FakeResult:
    def __init__(self, *, scalar_val: Any = None, rows: Optional[List[Dict[str, Any]]] = None, tuple_row: Any = None):
        self._scalar = scalar_val
        self._rows = rows or []
        self._tuple_row = tuple_row

    def scalar(self) -> Any:
        return self._scalar

    def fetchone(self) -> Any:
        return self._tuple_row

    def mappings(self) -> "_FakeResult":
        return self

    def __iter__(self):
        return iter(self._rows)


class _FakeEngine:
    """In-memory mock SQLAlchemy Engine recording executed SQL without real DB access."""

    def __init__(
        self,
        *,
        version: str,
        db_name: str = "urban_threat_detection",
        ssl_cipher: str = "TLS_AES_256_GCM_SHA384",
        table_rows: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        next_row_id_map: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        create_table_map: Optional[Dict[str, str]] = None,
        info_schema_auto_inc: Optional[Dict[str, Optional[int]]] = None,
    ) -> None:
        self.version = version
        self.db_name = db_name
        self.ssl_cipher = ssl_cipher
        self.table_rows = table_rows or {t: [] for t in mig.TABLE_MIGRATION_ORDER}
        self.next_row_id_map = next_row_id_map or {}
        self.create_table_map = create_table_map or {}
        self.info_schema_auto_inc = info_schema_auto_inc or {}
        self.executed_sql: List[str] = []
        self.disposed = False

    def dispose(self) -> None:
        self.disposed = True

    @contextmanager
    def connect(self):
        yield _FakeConnection(self)

    @contextmanager
    def begin(self):
        yield _FakeConnection(self)


class _FakeConnection:
    def __init__(self, eng: _FakeEngine) -> None:
        self.eng = eng

    def execute(self, stmt: Any, params: Optional[Dict[str, Any]] = None) -> _FakeResult:
        sql = " ".join(str(stmt).strip().split())
        self.eng.executed_sql.append(sql)
        upper = sql.upper()

        if upper == "SELECT VERSION()":
            return _FakeResult(scalar_val=self.eng.version)
        if upper == "SELECT DATABASE()":
            return _FakeResult(scalar_val=self.eng.db_name)
        if upper == "SHOW STATUS LIKE 'SSL_CIPHER'":
            return _FakeResult(tuple_row=("Ssl_cipher", self.eng.ssl_cipher))
        if upper.startswith("SELECT COUNT(*) FROM `"):
            tbl = sql.split("`")[1]
            return _FakeResult(scalar_val=len(self.eng.table_rows.get(tbl, [])))
        if "LEFT JOIN" in upper and upper.startswith("SELECT COUNT(*) FROM "):
            return _FakeResult(scalar_val=0)
        if upper.startswith("SHOW CREATE TABLE `"):
            tbl = sql.split("`")[1]
            default_ddl = (
                f"CREATE TABLE `{tbl}` (`id` int NOT NULL AUTO_INCREMENT, "
                f"PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */) "
                f"ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
            )
            ddl = self.eng.create_table_map.get(tbl, default_ddl)
            return _FakeResult(tuple_row=(tbl, ddl))
        if upper.startswith("SHOW TABLE `") and upper.endswith("NEXT_ROW_ID"):
            tbl = sql.split("`")[1]
            return _FakeResult(rows=self.eng.next_row_id_map.get(tbl, []))
        if "FROM INFORMATION_SCHEMA.TABLES" in upper:
            tbl = (params or {}).get("tbl")
            return _FakeResult(scalar_val=self.eng.info_schema_auto_inc.get(tbl))
        if upper.startswith("SELECT ") and " FROM " in upper:
            for tbl in mig.TABLE_MIGRATION_ORDER:
                if f"FROM {tbl}" in sql or f"FROM `{tbl}`" in sql:
                    return _FakeResult(rows=self.eng.table_rows.get(tbl, []))
        if upper.startswith("ALTER TABLE `") and "AUTO_INCREMENT = 0" in upper:
            return _FakeResult()
        raise AssertionError(f"Unexpected SQL in test mock: {sql}")


def test_extract_tidb_next_auto_inc_handles_all_allocator_configurations():
    # 1. Clustered integer PK with default AUTO_ID_CACHE = 0 (real TiDB Cloud behavior):
    #    _TIDB_ROWID is the active allocator (30002); AUTO_INCREMENT sits unused at 1.
    clustered_default_ddl = (
        "CREATE TABLE `users` (`id` int NOT NULL AUTO_INCREMENT, "
        "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */)"
    )
    clustered_default_rows = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    assert mig._extract_tidb_next_auto_inc(
        clustered_default_rows, create_table_sql=clustered_default_ddl
    ) == 30002
    assert mig._extract_tidb_next_auto_inc(clustered_default_rows) == 30002

    # 2. Clustered integer PK with AUTO_ID_CACHE = 1:
    #    AUTO_INCREMENT is active (4); _TIDB_ROWID stays unused at 1.
    auto_id_cache_1_ddl = (
        "CREATE TABLE `users` (`id` int NOT NULL AUTO_INCREMENT, "
        "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */) "
        "ENGINE=InnoDB /*T![auto_id_cache] AUTO_ID_CACHE=1 */"
    )
    auto_id_cache_1_rows = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 4, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    assert mig._extract_tidb_next_auto_inc(
        auto_id_cache_1_rows, create_table_sql=auto_id_cache_1_ddl
    ) == 4

    # 3. NONCLUSTERED primary key:
    #    Hidden `_tidb_rowid` uses _TIDB_ROWID, while `id` uses AUTO_INCREMENT.
    nonclustered_ddl = (
        "CREATE TABLE `incidents` (`id` int NOT NULL AUTO_INCREMENT, "
        "PRIMARY KEY (`id`) /*T![clustered_index] NONCLUSTERED */)"
    )
    nonclustered_rows = [
        {"COLUMN_NAME": "_tidb_rowid", "NEXT_GLOBAL_ROW_ID": 30001, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 7, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    assert mig._extract_tidb_next_auto_inc(
        nonclustered_rows, create_table_sql=nonclustered_ddl
    ) == 7
    assert mig._extract_tidb_next_auto_inc(nonclustered_rows) == 7

    # 4. AUTO_RANDOM primary key:
    auto_random_ddl = (
        "CREATE TABLE `events` (`id` bigint NOT NULL /*T![auto_rand] AUTO_RANDOM(5) */, "
        "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */)"
    )
    auto_random_rows = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 9, "ID_TYPE": "AUTO_RANDOM"},
    ]
    assert mig._extract_tidb_next_auto_inc(
        auto_random_rows, create_table_sql=auto_random_ddl
    ) == 9

    # 5. Case-insensitive column names and fallback NEXT_ROW_ID key:
    alt_rows = [
        {"column_name": "id", "next_row_id": 30001, "id_type": "AutoInc"},
    ]
    assert mig._extract_tidb_next_auto_inc(alt_rows) == 30001

    # 6. Ignore unrelated allocator rows when `id` allocator is absent:
    ignored_rows = [
        {"COLUMN_NAME": "_tidb_rowid", "NEXT_GLOBAL_ROW_ID": 5, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "seq_col", "NEXT_GLOBAL_ROW_ID": 9, "ID_TYPE": "SEQUENCE"},
    ]
    assert mig._extract_tidb_next_auto_inc(ignored_rows) is None


def test_verify_parity_tidb_clustered_default_uses_tidb_rowid_and_validates_empty(monkeypatch):
    rows = _sample_rows_by_table()
    # Mirrors real TiDB Cloud output where _TIDB_ROWID advanced (30002) and AUTO_INCREMENT stayed 1
    next_row_ids = {
        "users": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "cameras": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "video_jobs": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "incidents": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "emergency_reports": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "alerts": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
    }

    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(
        version="8.0.11-TiDB-v8.5.3",
        table_rows=rows,
        next_row_id_map=next_row_ids,
        info_schema_auto_inc={t: 0 for t in mig.TABLE_MIGRATION_ORDER},
    )

    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))
    assert mig.verify_parity(src, tgt) is True
    assert any("SHOW CREATE TABLE `users`" in q for q in tgt.executed_sql)
    assert any("SHOW TABLE `users` NEXT_ROW_ID" in q for q in tgt.executed_sql)
    assert not any("information_schema.TABLES" in q for q in tgt.executed_sql)

    # Empty table (cameras) must fail if active _TIDB_ROWID NEXT_GLOBAL_ROW_ID < 1
    bad_empty = dict(next_row_ids)
    bad_empty["cameras"] = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 0, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    tgt_bad_empty = _FakeEngine(
        version="8.0.11-TiDB-v8.5.3", table_rows=rows, next_row_id_map=bad_empty
    )
    assert mig.verify_parity(src, tgt_bad_empty) is False

    # Populated table (users, max_id=3) must fail if active _TIDB_ROWID < 4 even if AUTO_INCREMENT is high
    bad_pop = dict(next_row_ids)
    bad_pop["users"] = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 3, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 100, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    tgt_bad_pop = _FakeEngine(
        version="8.0.11-TiDB-v8.5.3", table_rows=rows, next_row_id_map=bad_pop
    )
    assert mig.verify_parity(src, tgt_bad_pop) is False


def test_verify_parity_tidb_supports_nonclustered_and_auto_id_cache_1(monkeypatch):
    rows = _sample_rows_by_table()
    create_ddls = {
        "users": (
            "CREATE TABLE `users` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */) "
            "/*T![auto_id_cache] AUTO_ID_CACHE=1 */"
        ),
        "cameras": (
            "CREATE TABLE `cameras` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] NONCLUSTERED */)"
        ),
        "video_jobs": (
            "CREATE TABLE `video_jobs` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] NONCLUSTERED */)"
        ),
        "incidents": (
            "CREATE TABLE `incidents` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */) AUTO_ID_CACHE=1"
        ),
        "emergency_reports": (
            "CREATE TABLE `emergency_reports` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */)"
        ),
        "alerts": (
            "CREATE TABLE `alerts` (`id` int NOT NULL AUTO_INCREMENT, "
            "PRIMARY KEY (`id`) /*T![clustered_index] CLUSTERED */)"
        ),
    }
    next_row_ids = {
        "users": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 4, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "cameras": [
            {"COLUMN_NAME": "_tidb_rowid", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "video_jobs": [
            {"COLUMN_NAME": "_tidb_rowid", "NEXT_GLOBAL_ROW_ID": 30001, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 3, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "incidents": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 7, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "emergency_reports": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 6, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
        "alerts": [
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 6, "ID_TYPE": "_TIDB_ROWID"},
            {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
        ],
    }

    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(
        version="8.0.11-TiDB-v8.5.3",
        table_rows=rows,
        next_row_id_map=next_row_ids,
        create_table_map=create_ddls,
    )

    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))
    assert mig.verify_parity(src, tgt) is True

    # If AUTO_ID_CACHE=1 table has AUTO_INCREMENT=1 (< 4) while _TIDB_ROWID is 30002, it must fail
    bad_cache_1 = dict(next_row_ids)
    bad_cache_1["users"] = [
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 30002, "ID_TYPE": "_TIDB_ROWID"},
        {"COLUMN_NAME": "id", "NEXT_GLOBAL_ROW_ID": 1, "ID_TYPE": "AUTO_INCREMENT"},
    ]
    tgt_bad = _FakeEngine(
        version="8.0.11-TiDB-v8.5.3",
        table_rows=rows,
        next_row_id_map=bad_cache_1,
        create_table_map=create_ddls,
    )
    assert mig.verify_parity(src, tgt_bad) is False


def test_verify_parity_ordinary_mysql_retains_information_schema_check(monkeypatch):
    rows = _sample_rows_by_table()
    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(
        version="8.4.3",
        table_rows=rows,
        info_schema_auto_inc={
            "users": 4,
            "cameras": None,
            "video_jobs": 3,
            "incidents": 7,
            "emergency_reports": 6,
            "alerts": 6,
        },
    )

    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))
    assert mig.verify_parity(src, tgt) is True
    assert any("information_schema.TABLES" in q for q in tgt.executed_sql)
    assert not any("NEXT_ROW_ID" in q for q in tgt.executed_sql)

    # Ordinary MySQL still fails when populated table reports AUTO_INCREMENT=0
    tgt_bad = _FakeEngine(
        version="8.4.3",
        table_rows=rows,
        info_schema_auto_inc={
            "users": 0,
            "cameras": 1,
            "video_jobs": 3,
            "incidents": 7,
            "emergency_reports": 6,
            "alerts": 6,
        },
    )
    assert mig.verify_parity(src, tgt_bad) is False


def test_verify_only_is_strictly_read_only(monkeypatch):
    rows = _sample_rows_by_table()
    next_row_ids = {
        t: [
            {
                "COLUMN_NAME": "id",
                "NEXT_GLOBAL_ROW_ID": (max((r["id"] for r in rows[t]), default=0) + 1),
                "ID_TYPE": "_TIDB_ROWID",
            },
            {
                "COLUMN_NAME": "id",
                "NEXT_GLOBAL_ROW_ID": 1,
                "ID_TYPE": "AUTO_INCREMENT",
            },
        ]
        for t in mig.TABLE_MIGRATION_ORDER
    }
    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(version="8.0.11-TiDB-v8.5.3", table_rows=rows, next_row_id_map=next_row_ids)

    monkeypatch.setattr(
        mig,
        "_build_source_mysql_config",
        lambda: (make_url("mysql+pymysql://u:p@localhost:3306/urban_threat_detection"), False, None),
    )
    monkeypatch.setattr(
        mig,
        "_build_target_tidb_config",
        lambda: (
            make_url("mysql+pymysql://u:p@gateway01.ap-northeast-1.prod.aws.tidbcloud.com:4000/urban_threat_detection"),
            None,
        ),
    )
    monkeypatch.setattr(
        mig,
        "create_configured_engine",
        lambda _url, **kwargs: src if kwargs.get("read_only") else tgt,
    )
    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))

    rc = mig.run_migration(verify_only=True)
    assert rc == 0

    forbidden = ("INSERT", "UPDATE", "DELETE", "ALTER", "CREATE", "DROP", "TRUNCATE")
    for sql in src.executed_sql + tgt.executed_sql:
        assert not any(sql.upper().startswith(kw) for kw in forbidden), f"Mutating SQL executed: {sql}"


def test_reset_auto_inc_cache_executes_only_reset_and_read_only_verify(monkeypatch):
    rows = _sample_rows_by_table()
    next_row_ids = {
        t: [
            {
                "COLUMN_NAME": "id",
                "NEXT_GLOBAL_ROW_ID": (max((r["id"] for r in rows[t]), default=0) + 1),
                "ID_TYPE": "AUTO_INCREMENT",
            }
        ]
        for t in mig.TABLE_MIGRATION_ORDER
    }
    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(version="8.0.11-TiDB-v8.5.3", table_rows=rows, next_row_id_map=next_row_ids)

    monkeypatch.setattr(
        mig,
        "_build_source_mysql_config",
        lambda: (make_url("mysql+pymysql://u:p@localhost:3306/urban_threat_detection"), False, None),
    )
    monkeypatch.setattr(
        mig,
        "_build_target_tidb_config",
        lambda: (
            make_url("mysql+pymysql://u:p@gateway01.ap-northeast-1.prod.aws.tidbcloud.com:4000/urban_threat_detection"),
            None,
        ),
    )
    monkeypatch.setattr(
        mig,
        "create_configured_engine",
        lambda _url, **kwargs: src if kwargs.get("read_only") else tgt,
    )
    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))
    monkeypatch.setattr(mig, "init_db", MagicMock(side_effect=AssertionError("init_db must not run")))

    rc = mig.run_migration(reset_auto_inc_cache=True)
    assert rc == 0

    alter_stmts = [s for s in tgt.executed_sql if s.upper().startswith("ALTER TABLE")]
    assert alter_stmts == [
        f"ALTER TABLE `{tbl}` AUTO_INCREMENT = 0" for tbl in mig.TABLE_MIGRATION_ORDER
    ]
    for sql in src.executed_sql + tgt.executed_sql:
        assert not any(
            sql.upper().startswith(kw)
            for kw in ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "TRUNCATE")
        )


def test_reset_auto_inc_cache_refuses_ordinary_mysql(monkeypatch):
    rows = _sample_rows_by_table()
    src = _FakeEngine(version="8.4.3", table_rows=rows)
    tgt = _FakeEngine(version="8.4.3", table_rows=rows)

    monkeypatch.setattr(
        mig,
        "_build_source_mysql_config",
        lambda: (make_url("mysql+pymysql://u:p@localhost:3306/urban_threat_detection"), False, None),
    )
    monkeypatch.setattr(
        mig,
        "_build_target_tidb_config",
        lambda: (
            make_url("mysql+pymysql://u:p@other-mysql:3306/urban_threat_detection"),
            None,
        ),
    )
    monkeypatch.setattr(
        mig,
        "create_configured_engine",
        lambda _url, **kwargs: src if kwargs.get("read_only") else tgt,
    )
    monkeypatch.setattr(mig, "_get_existing_tables", lambda _eng: set(mig.TABLE_MIGRATION_ORDER))

    rc = mig.run_migration(reset_auto_inc_cache=True)
    assert rc == 1
    assert not any(s.upper().startswith("ALTER TABLE") for s in tgt.executed_sql)


def test_cli_modes_mutually_exclusive(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["migrate_mysql_to_tidb.py", "--verify-only", "--reset-auto-inc-cache"],
    )
    with pytest.raises(SystemExit) as exc_info:
        mig.main()
    assert exc_info.value.code == 2
