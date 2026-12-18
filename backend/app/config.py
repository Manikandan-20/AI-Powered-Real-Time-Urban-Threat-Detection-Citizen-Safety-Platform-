"""Application configuration using Pydantic Settings."""

import json
from pathlib import Path
import re
from typing import Annotated, Any, List, Optional
from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_LOCAL_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
)
PRODUCTION_VERCEL_ORIGIN = "https://ai-powered-real-time-urban-threat-d.vercel.app"
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32
_DEFAULT_JWT_SECRET = "change-this-secret-key-in-production-env-only"
_PLACEHOLDER_JWT_SECRETS = frozenset(
    {
        _DEFAULT_JWT_SECRET,
        "replace-with-a-long-random-secret-key",
        "secret",
        "changeme",
        "change-me",
        "dev-secret",
        "jwt-secret",
        "your-secret-key",
    }
)
_PLACEHOLDER_DB_PASSWORDS = frozenset(
    {
        "replace-with-urban-app-mysql-password",
        "replace-with-password",
        "changeme",
    }
)


class Settings(BaseSettings):
    """Central configuration loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    # Application
    APP_NAME: str = "AI-Powered Urban Threat Detection & Citizen Safety Platform"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    CORS_ORIGINS: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_LOCAL_CORS_ORIGINS)
    )
    CORS_ORIGIN_REGEX: Optional[str] = Field(default=None)

    # Database (supports explicit DATABASE_URL or individual MySQL settings; defaults to SQLite)
    DATABASE_URL: Optional[str] = Field(default=None, repr=False)
    DB_HOST: str = Field(
        default="localhost",
        validation_alias=AliasChoices("DB_HOST", "MYSQL_HOST"),
    )
    DB_PORT: int = Field(
        default=3306,
        validation_alias=AliasChoices("DB_PORT", "MYSQL_PORT"),
    )
    DB_NAME: str = Field(
        default="urban_threat_detection",
        validation_alias=AliasChoices("DB_NAME", "MYSQL_DATABASE", "MYSQL_DB"),
    )
    DB_USER: str = Field(
        default="urban_app",
        validation_alias=AliasChoices("DB_USER", "MYSQL_USER"),
    )
    DB_PASSWORD: Optional[str] = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices("DB_PASSWORD", "MYSQL_PASSWORD"),
    )
    DB_SSL_ENABLED: bool = Field(
        default=False,
        validation_alias=AliasChoices("DB_SSL_ENABLED", "MYSQL_SSL_ENABLED"),
    )
    DB_SSL_CA: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("DB_SSL_CA", "MYSQL_SSL_CA"),
    )
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_RECYCLE: int = 300
    DB_ECHO: bool = False
    SQLITE_DB_PATH: Path = BASE_DIR / "urban_threat_detection.db"

    # Security & JWT
    JWT_SECRET_KEY: str = Field(
        default=_DEFAULT_JWT_SECRET,
        repr=False,
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Storage paths (configurable via UPLOAD_DIR / EVIDENCE_DIR env vars;
    # NOTE: Render's container filesystem is ephemeral — attach a persistent disk
    # or external object storage before relying on uploaded videos/evidence in production)
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    EVIDENCE_DIR: Path = BASE_DIR / "evidence"
    MODELS_DIR: Path = BASE_DIR / "models"

    # Upload limits
    MAX_UPLOAD_SIZE_MB: int = 200
    ALLOWED_VIDEO_EXTENSIONS: List[str] = Field(
        default_factory=lambda: [".mp4", ".avi", ".mov", ".mkv", ".webm"]
    )

    # Video processing & worker
    AUTO_PROCESS_UPLOADS: bool = True
    FRAME_SAMPLE_INTERVAL: int = 5  # Analyze every Nth frame to keep prototype responsive
    WORKER_POLL_INTERVAL_SECONDS: float = 3.0
    SAVE_ANNOTATED_VIDEO: bool = True

    # AI Model configuration (paths are optional; missing weights report model_not_configured)
    PERSON_MODEL_PATH: str = str(BASE_DIR / "models" / "yolo11n.pt")
    PERSON_CONFIDENCE_THRESHOLD: float = 0.45
    ENABLE_BYTETRACK: bool = True
    YOLO_DEVICE: str = "auto"  # "auto" selects GPU (0) when CUDA is available, else "cpu"

    VIOLENCE_MODEL_PATH: str = ""
    VIOLENCE_MODEL_ARCH: str = "r3d_18"  # Supported: r3d_18, slowfast
    VIOLENCE_CLIP_LENGTH: int = 16
    VIOLENCE_CLIP_STRIDE: int = 8
    VIOLENCE_CONFIDENCE_THRESHOLD: float = 0.70

    FIRE_SMOKE_MODEL_PATH: str = ""
    FIRE_MODEL_PATH: str = ""
    SMOKE_MODEL_PATH: str = ""
    FIRE_SMOKE_CONFIDENCE_THRESHOLD: float = 0.50

    # Crowd density thresholds
    CROWD_LOW_MAX: int = 5
    CROWD_MEDIUM_MAX: int = 15

    # Alert cooldown (seconds)
    ALERT_COOLDOWN_SECONDS: int = 30
    CROWD_ALERT_COOLDOWN_SECONDS: int = 45

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> List[str]:
        """Parse JSON-array or comma-separated CORS origins and reject wildcards."""
        if value is None:
            return []
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON in CORS_ORIGINS: {exc}") from exc
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be an array of origin strings.")
                items = parsed
            else:
                items = raw.split(",")
        elif isinstance(value, (list, tuple, set)):
            items = list(value)
        else:
            raise ValueError("CORS_ORIGINS must be a list of origin strings, JSON array, or CSV string.")

        cleaned: List[str] = []
        for item in items:
            if not isinstance(item, str):
                raise ValueError("Each CORS_ORIGINS entry must be a string.")
            origin = item.strip().rstrip("/")
            if not origin:
                continue
            if "*" in origin:
                raise ValueError("Wildcard CORS origins ('*') are not permitted.")
            if origin not in cleaned:
                cleaned.append(origin)
        return cleaned

    @field_validator("CORS_ORIGIN_REGEX", mode="before")
    @classmethod
    def _validate_cors_origin_regex(cls, value: Any) -> Optional[str]:
        """Validate optional CORS_ORIGIN_REGEX and reject overly broad catch-all patterns."""
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("CORS_ORIGIN_REGEX must be a regex string.")
        pattern_str = value.strip()
        if not pattern_str:
            return None
        try:
            compiled = re.compile(pattern_str)
        except re.error as exc:
            raise ValueError(f"Invalid CORS_ORIGIN_REGEX: {exc}") from exc
        if compiled.fullmatch("https://evil-untrusted-domain.example") or compiled.fullmatch(
            "http://evil-untrusted-domain.example"
        ):
            raise ValueError(
                "CORS_ORIGIN_REGEX is too broad; restrict it to an explicit preview domain pattern."
            )
        return pattern_str

    @field_validator("UPLOAD_DIR", mode="before")
    @classmethod
    def _resolve_upload_dir(cls, value: Any) -> Path:
        return cls._resolve_storage_dir(value, BASE_DIR / "uploads")

    @field_validator("EVIDENCE_DIR", mode="before")
    @classmethod
    def _resolve_evidence_dir(cls, value: Any) -> Path:
        return cls._resolve_storage_dir(value, BASE_DIR / "evidence")

    @field_validator("MODELS_DIR", mode="before")
    @classmethod
    def _resolve_models_dir(cls, value: Any) -> Path:
        return cls._resolve_storage_dir(value, BASE_DIR / "models")

    @staticmethod
    def _resolve_storage_dir(value: Any, default_path: Path) -> Path:
        if value is None:
            return default_path
        raw = str(value).strip()
        if not raw:
            return default_path
        candidate = Path(raw)
        if candidate.is_absolute():
            return candidate
        return (BASE_DIR / candidate).resolve()

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in {"production", "prod"}

    @model_validator(mode="after")
    def _apply_and_validate_production_settings(self) -> "Settings":
        if self.is_production and "CORS_ORIGINS" not in self.model_fields_set:
            self.CORS_ORIGINS = [PRODUCTION_VERCEL_ORIGIN]
        self.validate_runtime_settings()
        return self

    def validate_runtime_settings(self) -> None:
        """Enforce strict database, TLS, JWT, and CORS safeguards in production."""
        for origin in self.CORS_ORIGINS:
            if "*" in origin:
                raise ValueError("Wildcard CORS origins ('*') are not permitted.")

        if not self.is_production:
            return

        if not self.CORS_ORIGINS and not self.CORS_ORIGIN_REGEX:
            raise ValueError(
                "Production deployment requires at least one explicit origin in CORS_ORIGINS or CORS_ORIGIN_REGEX."
            )

        url = self.sqlalchemy_database_url
        if url.get_backend_name() != "mysql":
            raise ValueError(
                "ENVIRONMENT=production requires an explicit MySQL-compatible database configuration "
                "(SQLite fallback is not permitted in production)."
            )

        host = (url.host or "").strip()
        username = (url.username or "").strip()
        password = (url.password or "").strip()
        database = (url.database or "").strip()
        if not host or not username or not password or not database:
            raise ValueError(
                "Production database configuration is incomplete: host, username, password, "
                "and database name must all be configured."
            )
        if password.lower() in _PLACEHOLDER_DB_PASSWORDS:
            raise ValueError(
                "Production database password cannot use a placeholder value."
            )

        jwt_secret = (self.JWT_SECRET_KEY or "").strip()
        if (
            not jwt_secret
            or jwt_secret.lower() in _PLACEHOLDER_JWT_SECRETS
            or len(jwt_secret) < MIN_PRODUCTION_JWT_SECRET_LENGTH
            or len(set(jwt_secret)) < 8
        ):
            raise ValueError(
                f"ENVIRONMENT=production requires a strong JWT_SECRET_KEY "
                f"(at least {MIN_PRODUCTION_JWT_SECRET_LENGTH} non-placeholder characters)."
            )

    def resolve_model_path(self, raw_path: str) -> Path:
        """Resolve a configured model path relative to BASE_DIR when not absolute."""
        candidate = Path(raw_path)
        if candidate.is_absolute():
            return candidate
        if candidate.exists():
            return candidate.resolve()
        return (BASE_DIR / candidate).resolve()

    def format_model_path_for_status(self, model_path: Optional[Path]) -> Optional[str]:
        """Return a safe display path (relative to BASE_DIR when inside the repo)."""
        if model_path is None or not str(model_path).strip():
            return None
        try:
            return model_path.resolve().relative_to(BASE_DIR.resolve()).as_posix()
        except Exception:
            return model_path.name

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        self.MODELS_DIR.mkdir(parents=True, exist_ok=True)

    @property
    def sqlalchemy_database_url(self) -> URL:
        """Build the SQLAlchemy URL safely from DATABASE_URL or MySQL settings."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            url = make_url(self.DATABASE_URL.strip())
            if url.get_backend_name() == "mysql" and "charset" not in url.query:
                url = url.update_query_dict({"charset": "utf8mb4"})
            return url

        if self.DB_PASSWORD is not None and self.DB_PASSWORD != "":
            return URL.create(
                drivername="mysql+pymysql",
                username=self.DB_USER,
                password=self.DB_PASSWORD,
                host=self.DB_HOST,
                port=self.DB_PORT,
                database=self.DB_NAME,
                query={"charset": "utf8mb4"},
            )

        return make_url(f"sqlite:///{self.SQLITE_DB_PATH.as_posix()}")

    @property
    def safe_database_url(self) -> str:
        """Return a password-redacted database URL string safe for diagnostics."""
        return self.sqlalchemy_database_url.render_as_string(hide_password=True)

    def resolve_ssl_ca_path(self, raw_path: Optional[str] = None) -> Optional[Path]:
        """Resolve an explicit CA bundle path relative to BASE_DIR when not absolute."""
        target = (raw_path if raw_path is not None else self.DB_SSL_CA) or ""
        cleaned = target.strip()
        if not cleaned:
            return None
        candidate = Path(cleaned)
        if candidate.is_absolute():
            return candidate
        if candidate.exists():
            return candidate.resolve()
        return (BASE_DIR / candidate).resolve()

    @property
    def is_tidb_host(self) -> bool:
        url = self.sqlalchemy_database_url
        host = (url.host or "").strip().lower()
        return host.endswith(".tidbcloud.com")

    @property
    def requires_mysql_tls(self) -> bool:
        url = self.sqlalchemy_database_url
        if url.get_backend_name() != "mysql":
            return False
        return bool(
            self.DB_SSL_ENABLED
            or (self.DB_SSL_CA and self.DB_SSL_CA.strip())
            or "ssl_ca" in url.query
            or self.is_tidb_host
        )

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_database_url.get_backend_name() == "sqlite"

    @property
    def is_mysql(self) -> bool:
        return self.sqlalchemy_database_url.get_backend_name() == "mysql"


settings = Settings()
settings.ensure_directories()
