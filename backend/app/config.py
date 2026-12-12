"""Application configuration using Pydantic Settings."""

from pathlib import Path
from typing import List, Optional
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Central configuration loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "AI-Powered Urban Threat Detection & Citizen Safety Platform"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
        ]
    )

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
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 1800
    DB_ECHO: bool = False
    SQLITE_DB_PATH: Path = BASE_DIR / "urban_threat_detection.db"

    # Security & JWT
    JWT_SECRET_KEY: str = Field(
        default="change-this-secret-key-in-production-env-only",
        repr=False,
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Storage paths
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

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_database_url.get_backend_name() == "sqlite"

    @property
    def is_mysql(self) -> bool:
        return self.sqlalchemy_database_url.get_backend_name() == "mysql"


settings = Settings()
settings.ensure_directories()
