"""Unit tests for production database, JWT, CORS, and storage configuration."""

from __future__ import annotations

from pathlib import Path
import ssl
import sys

import pytest
from pydantic import ValidationError

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import (
    BASE_DIR,
    DEFAULT_LOCAL_CORS_ORIGINS,
    PRODUCTION_VERCEL_ORIGIN,
    Settings,
)
from app.database import build_mysql_ssl_context, create_configured_engine


_STRONG_JWT = "prod-jwt-secret-key-with-high-entropy-9f8a7b6c5d4e3f2a1b"
_SAMPLE_DB_PASS = "sample-tidb-pass-value-98765"


def _prod_kwargs(**overrides):
    base = {
        "_env_file": None,
        "ENVIRONMENT": "production",
        "DB_HOST": "gateway01.ap-northeast-1.prod.aws.tidbcloud.com",
        "DB_PORT": 4000,
        "DB_NAME": "urban_threat_detection",
        "DB_USER": "tidb_user",
        "DB_PASSWORD": _SAMPLE_DB_PASS,
        "JWT_SECRET_KEY": _STRONG_JWT,
    }
    base.update(overrides)
    return base


def test_production_rejects_sqlite_fallback_and_explicit_sqlite():
    with pytest.raises(ValidationError) as exc_fallback:
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DB_PASSWORD=None,
            DATABASE_URL=None,
            JWT_SECRET_KEY=_STRONG_JWT,
        )
    assert "SQLite fallback is not permitted in production" in str(exc_fallback.value)

    with pytest.raises(ValidationError) as exc_explicit:
        Settings(**_prod_kwargs(DATABASE_URL="sqlite:///./urban_threat_detection.db"))
    assert "SQLite fallback is not permitted in production" in str(exc_explicit.value)


def test_production_rejects_missing_or_placeholder_db_credentials_without_leaking():
    with pytest.raises(ValidationError) as exc_empty_host:
        Settings(**_prod_kwargs(DB_HOST=""))
    assert "Production database configuration is incomplete" in str(exc_empty_host.value)
    assert _SAMPLE_DB_PASS not in str(exc_empty_host.value)

    placeholder_pw = "replace-with-urban-app-mysql-password"
    with pytest.raises(ValidationError) as exc_placeholder:
        Settings(**_prod_kwargs(DB_PASSWORD=placeholder_pw))
    assert "placeholder value" in str(exc_placeholder.value)
    assert placeholder_pw not in str(exc_placeholder.value)

    with pytest.raises(ValidationError) as exc_url_no_pw:
        Settings(
            **_prod_kwargs(
                DB_PASSWORD=None,
                DATABASE_URL="mysql+pymysql://tidb_user@gateway01.ap-northeast-1.prod.aws.tidbcloud.com:4000/urban_threat_detection",
            )
        )
    assert "incomplete" in str(exc_url_no_pw.value)


def test_production_tidb_enables_strict_tls_and_redacts_password():
    cfg = Settings(**_prod_kwargs())
    assert cfg.is_production is True
    assert cfg.is_mysql is True
    assert cfg.is_tidb_host is True
    assert cfg.requires_mysql_tls is True
    assert cfg.DB_POOL_SIZE == 5
    assert cfg.DB_MAX_OVERFLOW == 5
    assert cfg.DB_POOL_RECYCLE == 300
    assert _SAMPLE_DB_PASS not in cfg.safe_database_url
    assert "gateway01.ap-northeast-1.prod.aws.tidbcloud.com:4000" in cfg.safe_database_url

    ctx = build_mysql_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
    assert ctx.minimum_version >= ssl.TLSVersion.TLSv1_2

    eng = create_configured_engine(
        cfg.sqlalchemy_database_url,
        ssl_enabled=cfg.requires_mysql_tls,
        ssl_ca=cfg.DB_SSL_CA,
    )
    try:
        assert eng.dialect.name == "mysql"
    finally:
        eng.dispose()


def test_development_preserves_local_mysql_and_sqlite_behavior():
    sqlite_cfg = Settings(_env_file=None, ENVIRONMENT="development")
    assert sqlite_cfg.is_production is False
    assert sqlite_cfg.is_sqlite is True
    assert sqlite_cfg.requires_mysql_tls is False

    local_mysql_cfg = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DB_HOST="localhost",
        DB_PORT=3306,
        DB_NAME="urban_threat_detection",
        DB_USER="urban_app",
        DB_PASSWORD="local-dev-password",
    )
    assert local_mysql_cfg.is_mysql is True
    assert local_mysql_cfg.is_tidb_host is False
    assert local_mysql_cfg.requires_mysql_tls is False


def test_production_jwt_secret_validation():
    # Default placeholder must fail in production without leaking secret
    with pytest.raises(ValidationError) as exc_default:
        Settings(**_prod_kwargs(JWT_SECRET_KEY="change-this-secret-key-in-production-env-only"))
    assert "JWT_SECRET_KEY" in str(exc_default.value)
    assert "change-this-secret-key-in-production-env-only" not in str(exc_default.value)

    # .env.example placeholder must fail
    with pytest.raises(ValidationError):
        Settings(**_prod_kwargs(JWT_SECRET_KEY="replace-with-a-long-random-secret-key"))

    # Too short (< 32 chars) must fail without leaking JWT or DB secrets
    short_secret = "too-short-jwt-secret"
    with pytest.raises(ValidationError) as exc_short:
        Settings(**_prod_kwargs(JWT_SECRET_KEY=short_secret))
    assert short_secret not in str(exc_short.value)
    assert _SAMPLE_DB_PASS not in str(exc_short.value)

    # Low entropy repeated string must fail
    with pytest.raises(ValidationError):
        Settings(**_prod_kwargs(JWT_SECRET_KEY="a" * 40))

    # Valid production secret passes
    cfg = Settings(**_prod_kwargs())
    assert cfg.JWT_SECRET_KEY == _STRONG_JWT


def test_cors_origins_parsing_defaults_and_wildcard_rejection(monkeypatch):
    # Development preserves local defaults
    dev_cfg = Settings(_env_file=None, ENVIRONMENT="development")
    assert dev_cfg.CORS_ORIGINS == list(DEFAULT_LOCAL_CORS_ORIGINS)

    # Production defaults strictly to the official Vercel origin
    prod_default = Settings(**_prod_kwargs())
    assert prod_default.CORS_ORIGINS == [PRODUCTION_VERCEL_ORIGIN]

    # JSON array via env var
    monkeypatch.setenv(
        "CORS_ORIGINS",
        f'["{PRODUCTION_VERCEL_ORIGIN}/", "http://localhost:5173"]',
    )
    json_cfg = Settings(**_prod_kwargs())
    assert json_cfg.CORS_ORIGINS == [PRODUCTION_VERCEL_ORIGIN, "http://localhost:5173"]

    # Comma-separated via env var
    monkeypatch.setenv(
        "CORS_ORIGINS",
        f" {PRODUCTION_VERCEL_ORIGIN}/ , http://127.0.0.1:5173 ",
    )
    csv_cfg = Settings(**_prod_kwargs())
    assert csv_cfg.CORS_ORIGINS == [PRODUCTION_VERCEL_ORIGIN, "http://127.0.0.1:5173"]

    # Wildcards rejected in both JSON and CSV forms
    monkeypatch.setenv("CORS_ORIGINS", '["*"]')
    with pytest.raises(ValidationError):
        Settings(**_prod_kwargs())

    monkeypatch.setenv("CORS_ORIGINS", "https://*.vercel.app")
    with pytest.raises(ValidationError):
        Settings(**_prod_kwargs())


def test_cors_origin_regex_validation():
    preview_regex = r"^https://ai-powered-real-time-urban-threat-d-[a-z0-9-]+\.vercel\.app$"
    cfg = Settings(**_prod_kwargs(CORS_ORIGIN_REGEX=preview_regex))
    assert cfg.CORS_ORIGIN_REGEX == preview_regex

    # Blank regex normalizes to None
    blank_cfg = Settings(**_prod_kwargs(CORS_ORIGIN_REGEX="   "))
    assert blank_cfg.CORS_ORIGIN_REGEX is None

    # Invalid regex rejected
    with pytest.raises(ValidationError):
        Settings(**_prod_kwargs(CORS_ORIGIN_REGEX="[unclosed"))

    # Catch-all wildcard regex rejected
    for broad in (".*", "^.*$", "https://.*"):
        with pytest.raises(ValidationError):
            Settings(**_prod_kwargs(CORS_ORIGIN_REGEX=broad))


def test_storage_paths_configurable_with_defaults(tmp_path: Path, monkeypatch):
    default_cfg = Settings(_env_file=None)
    assert default_cfg.UPLOAD_DIR == BASE_DIR / "uploads"
    assert default_cfg.EVIDENCE_DIR == BASE_DIR / "evidence"

    abs_uploads = tmp_path / "render_uploads"
    abs_evidence = tmp_path / "render_evidence"
    monkeypatch.setenv("UPLOAD_DIR", str(abs_uploads))
    monkeypatch.setenv("EVIDENCE_DIR", str(abs_evidence))
    abs_cfg = Settings(_env_file=None)
    assert abs_cfg.UPLOAD_DIR == abs_uploads
    assert abs_cfg.EVIDENCE_DIR == abs_evidence

    monkeypatch.setenv("UPLOAD_DIR", "custom_uploads")
    monkeypatch.setenv("EVIDENCE_DIR", "")
    rel_cfg = Settings(_env_file=None)
    assert rel_cfg.UPLOAD_DIR == (BASE_DIR / "custom_uploads").resolve()
    assert rel_cfg.EVIDENCE_DIR == BASE_DIR / "evidence"


def test_cors_middleware_allows_vercel_and_preview_regex_and_blocks_unknown():
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.testclient import TestClient

    preview_regex = r"^https://ai-powered-real-time-urban-threat-d-[a-z0-9-]+\.vercel\.app$"
    cfg = Settings(**_prod_kwargs(CORS_ORIGIN_REGEX=preview_regex))

    probe_app = FastAPI()
    probe_app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ORIGINS,
        allow_origin_regex=cfg.CORS_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @probe_app.get("/ping")
    def _ping():
        return {"ok": True}

    with TestClient(probe_app) as test_client:
        res_prod = test_client.get("/ping", headers={"Origin": PRODUCTION_VERCEL_ORIGIN})
        assert res_prod.headers.get("access-control-allow-origin") == PRODUCTION_VERCEL_ORIGIN
        assert res_prod.headers.get("access-control-allow-credentials") == "true"

        preview_origin = "https://ai-powered-real-time-urban-threat-d-pr42.vercel.app"
        res_preview = test_client.get("/ping", headers={"Origin": preview_origin})
        assert res_preview.headers.get("access-control-allow-origin") == preview_origin

        res_evil = test_client.get("/ping", headers={"Origin": "https://untrusted.example.com"})
        assert "access-control-allow-origin" not in res_evil.headers

