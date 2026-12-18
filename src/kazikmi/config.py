"""
Application configuration via environment variables.

All settings are loaded from .env or environment variables.
Pydantic Settings provides validation and type coercion.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """PostgreSQL connection configuration."""

    model_config = SettingsConfigDict(
        env_prefix="DATABASE_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    url: str = Field(default="postgresql+psycopg://postgres:changeme@localhost:5432/kazikmi", repr=False)
    isolated_schema: bool = False
    pool_size: int = Field(default=10, ge=1, le=100)
    max_overflow: int = Field(default=20, ge=0, le=100)
    echo: bool = False  # SQL logging


class RedisSettings(BaseSettings):
    """Redis connection configuration."""

    model_config = SettingsConfigDict(env_prefix="REDIS_")

    url: str = "redis://localhost:6379/0"


class CelerySettings(BaseSettings):
    """Celery task queue configuration."""

    model_config = SettingsConfigDict(env_prefix="CELERY_")

    broker_url: str = "redis://localhost:6379/1"
    result_backend: str = "redis://localhost:6379/2"


class ScrapeSettings(BaseSettings):
    """Scraping rate limits and behavior."""

    model_config = SettingsConfigDict(env_prefix="SCRAPE_")

    automated_access_enabled: bool = False
    rate_limit: float = Field(default=1.0, ge=0.1, le=10.0, description="Requests per second")
    max_concurrent: int = Field(default=5, ge=1, le=50)
    page_delay_min: float = Field(default=2.0, ge=0.5)
    page_delay_max: float = Field(default=5.0, ge=1.0)
    max_pages_per_run: int = Field(default=500, ge=1)
    request_timeout: int = Field(default=15, ge=5, le=60)
    max_retries: int = Field(default=3, ge=1, le=10)
    allowed_hosts: str = "market.example"

    # Marketplace login (optional — enables listing detail access)
    marketplace_email: str | None = Field(default=None, description="market.example login email")
    marketplace_password: str | None = Field(default=None, description="market.example login password")
    cookie_path: Path = Field(
        default=Path("./data/cookies.json"),
        description="Path to persist session cookies",
    )

    # User agents for rotation
    user_agents: list[str] = [
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    ]

    @field_validator("page_delay_max")
    @classmethod
    def delay_max_gte_min(cls, v: float, info) -> float:
        min_val = info.data.get("page_delay_min", 2.0)
        if v < min_val:
            raise ValueError(f"page_delay_max ({v}) must be >= page_delay_min ({min_val})")
        return v


class MLSettings(BaseSettings):
    """Machine learning model configuration."""

    model_config = SettingsConfigDict(env_prefix="ML_")

    artifacts_dir: Path = Path("./src/kazikmi/ml/models")
    current_model_version: str = "v1"
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    fair_band_base_pct: float = Field(default=10.0, description="Base ± percentage for 'fair' verdict")


NEON_MARKET_FILE = "neon_market.csv.gz"


class ReferenceDataSettings(BaseSettings):
    """Local, network-free reference-market dataset configuration."""

    model_config = SettingsConfigDict(env_prefix="REFERENCE_DATA_")

    enabled: bool = True
    path: Path = Path("./data") / NEON_MARKET_FILE
    pipeline_sync_enabled: bool = True
    pipeline_min_quality: float = Field(default=0.65, ge=0.0, le=1.0)
    market_history_path: Path = Path("./data/market_history.csv.gz")
    market_activity_path: Path = Path("./data/market_activity.sqlite3")
    min_peers: int = Field(default=3, ge=3, le=20)
    max_peers: int = Field(default=15, ge=3, le=50)

    @property
    def neon_only(self) -> bool:
        return self.path.name == NEON_MARKET_FILE

    @property
    def external_output(self) -> Path:
        if self.neon_only:
            return self.path
        return self.path.with_name("pipeline_reference.csv.gz")

    @field_validator("max_peers")
    @classmethod
    def max_peers_gte_min(cls, value: int, info) -> int:
        minimum = info.data.get("min_peers", 3)
        if value < minimum:
            raise ValueError("max_peers must be greater than or equal to min_peers")
        return value


class PipelineSourceSettings(BaseSettings):
    """Read-only connection to the standalone data-pipeline database."""

    model_config = SettingsConfigDict(
        env_prefix="PIPELINE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sync_enabled: bool = True
    sync_interval_minutes: int = Field(default=5, ge=1, le=1440)
    use_application_database: bool = False
    database_url: SecretStr | None = None
    db_host: str | None = None
    db_port: int = Field(default=5433, ge=1, le=65535)
    db_name: str | None = None
    db_user: str | None = None
    db_password: SecretStr | None = None

    @property
    def configured(self) -> bool:
        return bool(
            self.use_application_database or self.database_url
            or (self.db_host and self.db_name and self.db_user and self.db_password)
        )

    def connection_kwargs(self) -> dict[str, object]:
        if self.use_application_database:
            url = get_settings().application_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
            return {"conninfo": url}
        if self.database_url:
            return {"conninfo": self.database_url.get_secret_value()}
        if not self.configured:
            raise ValueError("Pipeline PostgreSQL bağlantısı yapılandırılmamış")
        return {
            "host": self.db_host,
            "port": self.db_port,
            "dbname": self.db_name,
            "user": self.db_user,
            "password": self.db_password.get_secret_value() if self.db_password else None,
        }


class APISettings(BaseSettings):
    """FastAPI server configuration."""

    model_config = SettingsConfigDict(env_prefix="API_")

    coming_soon: bool = True
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1024, le=65535)
    debug: bool = False
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    admin_api_key: str | None = None
    analyze_requests_per_minute: int = Field(default=10, ge=1, le=1000)


class LogSettings(BaseSettings):
    """Logging configuration."""

    model_config = SettingsConfigDict(env_prefix="LOG_")

    level: str = "INFO"
    format: str = "json"  # "json" or "console"


class NotificationSettings(BaseSettings):
    """SMTP delivery for triggered price alerts."""

    model_config = SettingsConfigDict(env_prefix="SMTP_")

    host: str | None = None
    port: int = Field(default=587, ge=1, le=65535)
    username: str | None = None
    password: str | None = None
    from_email: str | None = None
    use_tls: bool = True

    @property
    def enabled(self) -> bool:
        """Whether price-alert delivery is ready for product use."""
        return bool(self.host and self.from_email)


class Settings(BaseSettings):
    """Root settings container — aggregates all sub-settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    neon_database_url: SecretStr | None = None

    @property
    def application_database_url(self) -> str:
        """Resolve the server-only SQLAlchemy URL, preserving Neon options."""
        from sqlalchemy.engine import make_url

        raw = self.neon_database_url.get_secret_value() if self.neon_database_url else self.database.url
        url = make_url(raw)
        if url.drivername not in ("postgresql", "postgres", "postgresql+psycopg", "postgresql+psycopg_async"):
            raise ValueError("PostgreSQL bağlantısı gerekli")
        if self.neon_database_url or (url.host or "").endswith(".neon.tech"):
            if url.query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
                url = url.update_query_dict({"sslmode": "require"})
        return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)

    database: DatabaseSettings = DatabaseSettings()
    redis: RedisSettings = RedisSettings()
    celery: CelerySettings = CelerySettings()
    scrape: ScrapeSettings = ScrapeSettings()
    ml: MLSettings = MLSettings()
    reference_data: ReferenceDataSettings = ReferenceDataSettings()
    pipeline: PipelineSourceSettings = PipelineSourceSettings()
    api: APISettings = APISettings()
    log: LogSettings = LogSettings()
    notifications: NotificationSettings = NotificationSettings()

    def model_post_init(self, __context) -> None:
        from sqlalchemy.engine import make_url

        host = make_url(self.application_database_url).host or ""
        if host.lower().endswith(".neon.tech"):
            self.database.isolated_schema = True
        if self.reference_data.neon_only or self.pipeline.use_application_database or host.lower().endswith(".neon.tech"):
            self.pipeline.use_application_database = True
            self.reference_data.path = self.reference_data.path.with_name(NEON_MARKET_FILE)
            self.reference_data.pipeline_sync_enabled = False

    # Project paths
    project_root: Path = Path(__file__).resolve().parent.parent.parent
    data_dir: Path = Path(__file__).resolve().parent.parent.parent / "data"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Singleton settings instance — cached after first call."""
    return Settings()
